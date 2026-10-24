"""Optional OpenCV + per-camera Ultralytics tracking adapter.

Capture/encode and inference run independently. A single latest-frame slot
feeds the sampled detector, so inference lag cannot accumulate a stale queue.
"""
from __future__ import annotations

import os
import math
import threading
import time
from typing import Any, Callable


class VisionUnavailable(RuntimeError):
    pass


def _point_in_polygon(x: float, y: float, polygon: list[list[float]]) -> bool:
    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def vision_ready() -> tuple[bool, str]:
    try:
        import cv2  # noqa: F401
    except Exception:
        return False, "OpenCV is not installed. Install requirements-vision.txt."
    model = os.getenv("AEGIS_MODEL_PATH", "")
    if not model:
        return False, "Set AEGIS_MODEL_PATH to locally installed person-detector weights."
    if not os.path.isfile(model):
        return False, "The configured AEGIS_MODEL_PATH does not exist."
    try:
        import ultralytics  # noqa: F401
    except Exception:
        return False, "Ultralytics is not installed. Install requirements-vision.txt."
    return True, "Ready"


class CameraWorker:
    def __init__(self, camera: dict[str, Any], stream_url: str, on_update: Callable[..., None]):
        ready, message = vision_ready()
        if not ready:
            raise VisionUnavailable(message)
        self.camera = camera
        self.stream_url = stream_url
        self.on_update = on_update
        self.stop_event = threading.Event()
        self.open_event = threading.Event()
        self.state_lock = threading.Lock()
        self.latest_frame = None
        self.latest_jpeg: bytes | None = None
        self.image_boundary: list[list[float]] = camera.get("image_boundary") or []
        self.boundary_rule: str = camera.get("boundary_rule") or "safe"
        self.sequence = 0
        self.boxes: list[tuple[float,float,float,float,int,float]] = []
        self.people = 0
        self.people_in_boundary: int | None = None
        self.last_inference: str | None = None
        self.fps = 0.0
        self.latency_ms: int | None = None
        self.dropped = 0
        self.error = ""
        self.video_problem = ""
        self.mobile_last_frame = 0.0
        self.mobile_health_state = "connecting"
        self.mobile_started = time.monotonic()
        self.mobile_frame_count = 0
        self.mobile_fps_started = self.mobile_started
        self.posture_tracks: dict[int, dict[str, Any]] = {}
        capture_target = self._capture_mobile if camera.get("source") == "mobile" else self._capture
        self.capture_thread = threading.Thread(target=capture_target, name=f"capture-{camera['id']}", daemon=True)
        self.inference_thread = threading.Thread(target=self._infer, name=f"infer-{camera['id']}", daemon=True)
        self.capture_thread.start()
        self.inference_thread.start()

    def snapshot(self) -> dict[str, Any]:
        with self.state_lock:
            return {"frame": self.latest_jpeg, "people": self.people, "error": self.error,
                    "fps": round(self.fps, 1), "latency_ms": self.latency_ms,
                    "dropped_frames": self.dropped, "last_inference": self.last_inference,
                    "people_in_boundary": self.people_in_boundary,
                    "video_problem": self.video_problem}

    def push_mobile_jpeg(self, data: bytes) -> None:
        """Accept one bounded JPEG frame from a paired phone browser."""
        import cv2
        import numpy as np
        encoded = np.frombuffer(data, dtype=np.uint8)
        frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if frame is None or frame.size == 0:
            raise ValueError("The phone did not send a valid JPEG frame.")
        height, width = frame.shape[:2]
        if width > 1920 or height > 1920 or width < 160 or height < 120:
            raise ValueError("Phone frames must be between 160px and 1920px in each dimension.")
        now = time.monotonic()
        with self.state_lock:
            self.sequence += 1
            self.latest_frame = frame
            self.mobile_last_frame = now
            self.mobile_frame_count += 1
            fps_elapsed=now-self.mobile_fps_started
            if fps_elapsed>=2:
                self.fps=self.mobile_frame_count/max(.1,fps_elapsed)
                self.mobile_frame_count=0;self.mobile_fps_started=now
            self.video_problem = ""
            self.error = ""
            self.mobile_health_state = "online"
            fps=round(self.fps,1)
        self.on_update(self.camera["id"], status="online", fps=fps,
                       last_seen=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),video_stale=False, video_problem="")

    def _capture_mobile(self) -> None:
        """Monitor phone frame freshness; received frames feed the same inference worker."""
        while not self.stop_event.wait(.5):
            now = time.monotonic()
            with self.state_lock:
                last_frame = self.mobile_last_frame
                previous = self.mobile_health_state
                if (last_frame and now - last_frame <= 8) or (not last_frame and now-self.mobile_started <= 12):
                    continue
                self.latest_jpeg = None
                self.mobile_health_state = "offline"
                self.video_problem = "Phone camera stopped sending fresh frames."
            if previous != "offline":
                self.on_update(self.camera["id"], status="offline", video_stale=True,
                               video_problem="Phone camera stopped sending fresh frames.")
        self.on_update(self.camera["id"], status="offline", video_stale=True,
                       video_problem="Phone camera disconnected.")

    def stop(self) -> None:
        self.stop_event.set()

    def restart_inference(self) -> None:
        if self.inference_thread.is_alive():
            return
        with self.state_lock:
            self.error = ""
        self.inference_thread = threading.Thread(target=self._infer, name=f"infer-{self.camera['id']}", daemon=True)
        self.inference_thread.start()

    def _capture(self) -> None:
        import cv2
        retry_seconds = 1.0
        frame_count = 0
        fps_started = time.monotonic()
        health_updated = 0.0
        previous_signature = None
        frozen_samples = 0
        dark_samples = 0
        healthy_samples = 0
        while not self.stop_event.is_set():
            capture = None
            try:
                if self.camera.get("source") == "webcam":
                    device_index = int(self.stream_url)
                    backend = getattr(cv2, "CAP_DSHOW", cv2.CAP_ANY)
                    capture = cv2.VideoCapture(device_index, backend)
                else:
                    capture = cv2.VideoCapture(self.stream_url, cv2.CAP_FFMPEG)
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                for attr, value in ((getattr(cv2,"CAP_PROP_OPEN_TIMEOUT_MSEC",53),5000),
                                    (getattr(cv2,"CAP_PROP_READ_TIMEOUT_MSEC",54),5000)):
                    try: capture.set(attr, value)
                    except Exception: pass
                if not capture.isOpened():
                    capture.release()
                    raise RuntimeError("Could not open camera device" if self.camera.get("source") == "webcam" else "Could not open RTSP stream")
                retry_seconds = 1.0
                self.error = ""
                self.on_update(self.camera["id"], status="online", error="")
                self.open_event.set()
                while not self.stop_event.is_set():
                    ok, frame = capture.read()
                    if not ok or frame is None:
                        raise RuntimeError("Stream stopped producing frames")
                    now = time.monotonic()
                    with self.state_lock:
                        self.sequence += 1
                        sequence = self.sequence
                        self.latest_frame = frame
                        boxes = list(self.boxes)
                        image_boundary = [list(point) for point in self.image_boundary]
                        boundary_rule = self.boundary_rule
                    if sequence % 5 == 0:
                        tiny = cv2.resize(frame, (32, 18), interpolation=cv2.INTER_AREA)
                        signature = tiny.tobytes()
                        frozen_samples = frozen_samples + 5 if signature == previous_signature else 0
                        previous_signature = signature
                        mean_light = sum(cv2.mean(tiny)[:3]) / 3
                        dark_samples = dark_samples + 5 if mean_light < 4 else 0
                        healthy_samples = healthy_samples + 5 if mean_light >= 4 and frozen_samples == 0 else 0
                        with self.state_lock:
                            old_problem = self.video_problem
                            if frozen_samples >= 120:
                                self.video_problem = "Frozen frames detected; verify the video source."
                            elif dark_samples >= 120:
                                self.video_problem = "Near-black video detected; verify lighting and camera output."
                            elif old_problem and healthy_samples < 30:
                                self.video_problem = old_problem
                            else:
                                self.video_problem = ""
                    display = frame.copy()
                    width_scale = frame.shape[1] / min(960, frame.shape[1])
                    sample_width = max(1, int(frame.shape[1] / width_scale))
                    sample_height = max(1, int(frame.shape[0] / width_scale))
                    for x1,y1,x2,y2,track_id,conf in boxes:
                        p1=(int(x1*width_scale),int(y1*width_scale)); p2=(int(x2*width_scale),int(y2*width_scale))
                        center=(int((x1+x2)*.5*width_scale),int((y1+y2)*.5*width_scale))
                        nx=((x1+x2)*.5)/sample_width; ny=((y1+y2)*.5)/sample_height
                        classification="uncertain"
                        if image_boundary:
                            inside=_point_in_polygon(nx,ny,image_boundary)
                            if boundary_rule=="safe": classification="permitted" if inside else "restricted"
                            elif inside: classification="restricted"
                        color=(65,220,85) if classification=="permitted" else (55,55,245) if classification=="restricted" else (0,215,255)
                        cv2.rectangle(display,p1,p2,color,2)
                        cv2.circle(display,center,5,color,-1)
                        cv2.putText(display,f"#{track_id} {conf:.2f} · {classification}",(p1[0],max(18,p1[1]-6)),cv2.FONT_HERSHEY_SIMPLEX,.48,color,1,cv2.LINE_AA)
                    cv2.putText(display,"LIVE VIDEO · GREEN PERMITTED / RED RULE ALERT / YELLOW UNMAPPED",(16,30),cv2.FONT_HERSHEY_SIMPLEX,.55,(0,220,180),2,cv2.LINE_AA)
                    with self.state_lock:
                        video_problem = self.video_problem
                    if video_problem:
                        cv2.putText(display,"VIDEO QUALITY WARNING - VERIFY FEED",(16,58),cv2.FONT_HERSHEY_SIMPLEX,.58,(0,110,255),2,cv2.LINE_AA)
                    encoded,jpg=cv2.imencode(".jpg",display,[int(cv2.IMWRITE_JPEG_QUALITY),82])
                    if encoded:
                        with self.state_lock:
                            self.latest_jpeg=jpg.tobytes()
                            frame_count += 1
                            elapsed=max(.1,now-fps_started)
                            if elapsed>=3:
                                self.fps=frame_count/elapsed
                                frame_count=0;fps_started=now
                    if now-health_updated>=2.0:
                        health_updated=now
                        if video_problem:
                            self.on_update(self.camera["id"],status="degraded",video_stale=True,video_problem=video_problem)
                        else:
                            self.on_update(self.camera["id"],last_seen=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),video_stale=False,video_problem="")
                    if sequence % 120 == 0:
                        snap=self.snapshot()
                        self.on_update(self.camera["id"],fps=snap["fps"],latency_ms=snap["latency_ms"],dropped_frames=snap["dropped_frames"])
                capture.release()
            except Exception as exc:
                message = str(exc)
                if "rtsp" in message.lower() or "@" in message or "://" in message:
                    message = "RTSP connection failed"
                elif not message:
                    message = f"Camera connection failed ({type(exc).__name__})"
                with self.state_lock:
                    self.error = message[:160]
                    self.latest_jpeg = None
                self.on_update(self.camera["id"],status="offline",error=self.error)
                self.open_event.set()
                if self.stop_event.wait(retry_seconds): break
                retry_seconds=min(15.0,retry_seconds*2)
            finally:
                try:
                    if capture is not None: capture.release()
                except Exception: pass

    def _infer(self) -> None:
        try:
            import cv2
            from ultralytics import YOLO
            model=YOLO(os.environ["AEGIS_MODEL_PATH"])
        except Exception as exc:
            with self.state_lock: self.error=f"Could not load local detector: {type(exc).__name__}"
            self.on_update(self.camera["id"],status="degraded",error=self.error)
            return
        interval=max(.2,min(3.0,float(os.getenv("AEGIS_SAMPLE_SECONDS",".5"))))
        sampled_sequence=0
        last_run=0.0
        while not self.stop_event.is_set():
            if time.monotonic()-last_run < interval:
                self.stop_event.wait(.025); continue
            with self.state_lock:
                frame=self.latest_frame
                sequence=self.sequence
                image_boundary=[list(point) for point in self.image_boundary]
            if frame is None or sequence==sampled_sequence:
                self.stop_event.wait(.05);continue
            # Replace the sample with the newest frame. Count skipped frames as
            # intentionally dropped inference work; the video thread keeps going.
            if sampled_sequence:
                skipped=max(0,sequence-sampled_sequence-1)
                with self.state_lock:self.dropped+=skipped
            sampled_sequence=sequence
            last_run=time.monotonic()
            try:
                scale=min(1.0,960/frame.shape[1])
                sample=cv2.resize(frame,(int(frame.shape[1]*scale),int(frame.shape[0]*scale))) if scale<1 else frame
                started=time.monotonic()
                result=model.track(sample,persist=True,tracker="bytetrack.yaml",classes=[0],verbose=False)[0]
                inference_ms=int((time.monotonic()-started)*1000)
                boxes=[]
                if result.boxes is not None:
                    ids=result.boxes.id.int().cpu().tolist() if result.boxes.id is not None else [-1]*len(result.boxes)
                    coords=result.boxes.xyxy.cpu().tolist();confidences=result.boxes.conf.cpu().tolist()
                    boxes=[(*map(float,box),int(tid),float(conf)) for box,tid,conf in zip(coords,ids,confidences)]
                people=len(boxes)
                people_in_boundary=sum(1 for x1,y1,x2,y2,_track_id,_conf in boxes
                                       if image_boundary and _point_in_polygon((x1+x2)*.5/max(1,sample.shape[1]),(y1+y2)*.5/max(1,sample.shape[0]),image_boundary)) if image_boundary else None
                # Conservative posture cue only: a tracked, unusually wide box
                # low in frame that remains almost stationary for several seconds.
                # This is not a trained fall detector or medical assessment.
                now_mono=time.monotonic(); possible_falls=[]; seen_tracks=set()
                frame_h,frame_w=sample.shape[:2]
                for x1,y1,x2,y2,track_id,conf in boxes:
                    if track_id < 0: continue
                    seen_tracks.add(track_id)
                    width=max(1.0,x2-x1);height=max(1.0,y2-y1)
                    center=((x1+x2)*.5/frame_w,(y1+y2)*.5/frame_h)
                    lying_cue=width/height>=1.15 and y2/frame_h>=.55 and conf>=.45
                    state=self.posture_tracks.get(track_id)
                    if lying_cue:
                        if state and now_mono-state["last"]<=2.0 and math.dist(center,state["center"])<=.08:
                            state["last"]=now_mono;state["center"]=center
                        else:
                            state={"started":now_mono,"last":now_mono,"center":center};self.posture_tracks[track_id]=state
                        duration=now_mono-state["started"]
                        if duration>=3.0:
                            possible_falls.append({"track_id":track_id,"duration_seconds":round(duration,1),"confidence":0.5})
                    else:
                        self.posture_tracks.pop(track_id,None)
                for track_id,state in list(self.posture_tracks.items()):
                    if now_mono-state["last"]>2.0 or track_id not in seen_tracks:
                        self.posture_tracks.pop(track_id,None)
                with self.state_lock:
                    self.boxes=boxes;self.people=people;self.latency_ms=inference_ms
                    self.people_in_boundary=people_in_boundary
                    self.last_inference=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime());self.error=""
                    last_inference=self.last_inference
                    video_problem=self.video_problem
                self.on_update(self.camera["id"],status="degraded" if video_problem else "online",people=people,
                               people_in_boundary=people_in_boundary,last_inference=last_inference,inference_ms=inference_ms,timestamp=time.time(),
                               video_stale=bool(video_problem),video_problem=video_problem,possible_falls=possible_falls)
                if self.camera.get("source") == "mobile":
                    display=sample.copy()
                    for x1,y1,x2,y2,track_id,conf in boxes:
                        color=(0,180,255) if any(f["track_id"]==track_id for f in possible_falls) else (50,220,90)
                        cv2.rectangle(display,(int(x1),int(y1)),(int(x2),int(y2)),color,2)
                        cv2.circle(display,(int((x1+x2)*.5),int((y1+y2)*.5)),5,color,-1)
                        cv2.putText(display,f"#{track_id} {conf:.2f}",(int(x1),max(18,int(y1)-6)),cv2.FONT_HERSHEY_SIMPLEX,.48,color,1,cv2.LINE_AA)
                    cv2.putText(display,"PHONE CAMERA · LIVE PERSON TRACKS · VERIFY ALERTS",(12,24),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,220,180),1,cv2.LINE_AA)
                    encoded,jpg=cv2.imencode(".jpg",display,[int(cv2.IMWRITE_JPEG_QUALITY),78])
                    if encoded:
                        with self.state_lock:self.latest_jpeg=jpg.tobytes()
            except Exception as exc:
                with self.state_lock:self.error=f"Inference error: {type(exc).__name__}"
                self.on_update(self.camera["id"],status="degraded",error=self.error)


class CameraManager:
    def __init__(self, on_update: Callable[..., None]):
        self.on_update=on_update
        self.workers:dict[str,CameraWorker]={}
        self.lock=threading.RLock()

    def start(self,camera:dict[str,Any],stream_url:str)->CameraWorker:
        with self.lock:
            current=self.workers.get(camera["id"])
            if current and current.capture_thread.is_alive():
                if not current.inference_thread.is_alive(): current.restart_inference()
                return current
            if current: current.stop()
            worker=CameraWorker(camera,stream_url,self.on_update)
            self.workers[camera["id"]]=worker
            return worker

    def get(self,camera_id:str)->CameraWorker|None:
        with self.lock:return self.workers.get(camera_id)

    def stop(self,camera_id:str)->None:
        with self.lock:worker=self.workers.pop(camera_id,None)
        if worker:worker.stop()

    def close(self)->None:
        with self.lock:
            workers=list(self.workers.values());self.workers.clear()
        for worker in workers:worker.stop()
