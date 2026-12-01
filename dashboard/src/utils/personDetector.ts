import * as tf from '@tensorflow/tfjs';
import * as cocoSsd from '@tensorflow-models/coco-ssd';

export interface PersonBox {
  bbox: [number, number, number, number]; // [x, y, width, height]
  score: number;
}

let modelPromise: Promise<cocoSsd.ObjectDetection> | null = null;

/**
 * Lazily load and cache the open-source COCO-SSD person detection model in-browser.
 * Runs 100% locally on WebGL/CPU — zero video frames or biometrics leave the device.
 */
export async function getPersonDetector(): Promise<cocoSsd.ObjectDetection> {
  if (!modelPromise) {
    modelPromise = (async () => {
      await tf.ready();
      return cocoSsd.load({ base: 'lite_mobilenet_v2' });
    })();
  }
  return modelPromise;
}

/**
 * Detect people in a live <video>, <img>, or <canvas> element and draw bounding boxes
 * onto the overlay <canvas>. Returns the exact count of detected people (0 if none).
 */
export async function detectAndDrawPeople(
  source: HTMLVideoElement | HTMLImageElement | HTMLCanvasElement,
  overlayCanvas: HTMLCanvasElement,
  minScore = 0.42,
): Promise<number> {
  const model = await getPersonDetector();
  const predictions = await model.detect(source);
  const people = predictions.filter(
    (p) => p.class === 'person' && p.score >= minScore,
  );

  const srcWidth =
    source instanceof HTMLVideoElement
      ? source.videoWidth
      : source instanceof HTMLImageElement
        ? source.naturalWidth
        : source.width;
  const srcHeight =
    source instanceof HTMLVideoElement
      ? source.videoHeight
      : source instanceof HTMLImageElement
        ? source.naturalHeight
        : source.height;

  if (srcWidth > 0 && srcHeight > 0) {
    if (overlayCanvas.width !== srcWidth) overlayCanvas.width = srcWidth;
    if (overlayCanvas.height !== srcHeight) overlayCanvas.height = srcHeight;
  }

  const ctx = overlayCanvas.getContext('2d');
  if (!ctx) return people.length;

  ctx.clearRect(0, 0, overlayCanvas.width, overlayCanvas.height);

  for (const person of people) {
    const [x, y, w, h] = person.bbox;
    const pct = Math.round(person.score * 100);

    // Crisp tactical cyan bounding box
    ctx.strokeStyle = '#38BDF8';
    ctx.lineWidth = Math.max(2, Math.round(overlayCanvas.width / 320));
    ctx.strokeRect(x, y, w, h);

    // Label pill
    const label = `PERSON ${pct}%`;
    ctx.font = 'bold 12px Inter, system-ui, sans-serif';
    const textW = ctx.measureText(label).width;
    const padX = 6;
    const pillH = 18;
    const pillY = Math.max(0, y - pillH);

    ctx.fillStyle = 'rgba(14, 165, 233, 0.88)';
    ctx.fillRect(x, pillY, textW + padX * 2, pillH);

    ctx.fillStyle = '#FFFFFF';
    ctx.fillText(label, x + padX, pillY + 13);
  }

  return people.length;
}
