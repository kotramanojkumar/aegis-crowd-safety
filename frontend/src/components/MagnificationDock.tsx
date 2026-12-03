import {
  motion,
  MotionValue,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
  type SpringOptions,
  AnimatePresence,
} from "framer-motion";
import React, { Children, cloneElement, useEffect, useMemo, useRef, useState } from "react";

export type DockItemData = {
  icon: React.ReactNode;
  label: React.ReactNode;
  onClick: () => void;
  className?: string;
  active?: boolean;
  badge?: number;
};

export type DockProps = {
  items: DockItemData[];
  className?: string;
  distance?: number;
  panelHeight?: number;
  baseItemSize?: number;
  dockHeight?: number;
  magnification?: number;
  spring?: SpringOptions;
  darkMode?: boolean;
};

type DockItemProps = {
  className?: string;
  children: React.ReactNode;
  onClick?: () => void;
  mouseX: MotionValue<number>;
  spring: SpringOptions;
  distance: number;
  baseItemSize: number;
  magnification: number;
  active?: boolean;
  badge?: number;
  darkMode: boolean;
  reducedMotion: boolean;
};

function DockItem({
  children,
  className = "",
  onClick,
  mouseX,
  spring,
  distance,
  magnification,
  baseItemSize,
  active = false,
  badge = 0,
  darkMode,
  reducedMotion,
}: DockItemProps) {
  const ref = useRef<HTMLDivElement>(null);
  const isHovered = useMotionValue(0);

  const mouseDistance = useTransform(mouseX, (val) => {
    const rect = ref.current?.getBoundingClientRect() ?? {
      x: 0,
      width: baseItemSize,
    };
    return val - rect.x - baseItemSize / 2;
  });

  const targetSize = useTransform(
    mouseDistance,
    [-distance, 0, distance],
    [baseItemSize, reducedMotion ? baseItemSize : magnification, baseItemSize]
  );
  const size = useSpring(targetSize, spring);

  const surfaceCls = active
    ? "cs-cta border-[#60a5fa]/60"
    : darkMode
    ? "bg-[#111]/90 border-white/[0.08] text-gray-300 hover:border-[#3b82f6]/60 hover:text-white"
    : "bg-white/95 border-slate-300 text-slate-700 hover:border-slate-400";

  return (
    <motion.div
      ref={ref}
      style={{
        width: size,
        height: size,
      }}
      onHoverStart={() => isHovered.set(1)}
      onHoverEnd={() => isHovered.set(0)}
      onFocus={() => isHovered.set(1)}
      onBlur={() => isHovered.set(0)}
      onClick={onClick}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onClick?.();
        }
      }}
      className={`relative inline-flex items-center justify-center rounded-full border shadow-lg cursor-pointer transition-colors ${surfaceCls} ${className}`}
      tabIndex={0}
      role="button"
      aria-pressed={active}
    >
      {Children.map(children, (child) =>
        React.isValidElement(child)
          ? cloneElement(child as React.ReactElement<{ isHovered?: MotionValue<number>; darkMode?: boolean }>, {
              isHovered,
              darkMode,
            })
          : child
      )}
      {badge > 0 && (
        <span className="absolute -top-1 -right-1 rounded-full bg-rose-500 text-white text-[9px] leading-none px-1.5 py-0.5 font-bold shadow">
          {badge}
        </span>
      )}
      {active && <span className="absolute -bottom-1.5 left-1/2 -translate-x-1/2 w-1.5 h-1.5 rounded-full bg-[#60a5fa]" />}
    </motion.div>
  );
}

type DockLabelProps = {
  className?: string;
  children: React.ReactNode;
  isHovered?: MotionValue<number>;
  darkMode?: boolean;
};

function DockLabel({ children, className = "", isHovered, darkMode = true }: DockLabelProps) {
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    if (!isHovered) return;
    const unsubscribe = isHovered.on("change", (latest) => {
      setIsVisible(latest === 1);
    });
    return () => unsubscribe();
  }, [isHovered]);

  return (
    <AnimatePresence>
      {isVisible && (
        <motion.div
          initial={{ opacity: 0, y: 0 }}
          animate={{ opacity: 1, y: -10 }}
          exit={{ opacity: 0, y: 0 }}
          transition={{ duration: 0.16 }}
          className={`${className} pointer-events-none absolute -top-8 left-1/2 w-fit whitespace-pre rounded-md border px-2.5 py-1 text-[11px] font-medium shadow-md ${
            darkMode
              ? "border-slate-700 bg-slate-900/95 text-slate-100"
              : "border-slate-200 bg-white/95 text-slate-900"
          }`}
          role="tooltip"
          style={{ x: "-50%" }}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

type DockIconProps = {
  className?: string;
  children: React.ReactNode;
  isHovered?: MotionValue<number>;
};

function DockIcon({ children, className = "" }: DockIconProps) {
  return <div className={`flex items-center justify-center ${className}`}>{children}</div>;
}

export function MagnificationDock({
  items,
  className = "",
  spring = { mass: 0.1, stiffness: 150, damping: 12 },
  magnification = 62,
  distance = 160,
  panelHeight = 58,
  dockHeight = 96,
  baseItemSize = 42,
  darkMode = true,
}: DockProps) {
  const mouseX = useMotionValue(Infinity);
  const isHovered = useMotionValue(0);
  const reducedMotion = Boolean(useReducedMotion());

  const maxHeight = useMemo(
    () => Math.max(dockHeight, magnification + magnification / 2 + 4),
    [dockHeight, magnification]
  );
  const heightRow = useTransform(isHovered, [0, 1], [panelHeight, reducedMotion ? panelHeight : maxHeight]);
  const height = useSpring(heightRow, spring);

  return (
    <motion.div
      style={{ height, scrollbarWidth: "none" }}
      className="pointer-events-none flex max-w-full items-end justify-center"
    >
      <motion.div
        onMouseMove={({ pageX }) => {
          isHovered.set(1);
          mouseX.set(pageX);
        }}
        onMouseLeave={() => {
          isHovered.set(0);
          mouseX.set(Infinity);
        }}
        className={`pointer-events-auto cs-glass flex items-end w-fit gap-2.5 sm:gap-3 rounded-3xl border pb-2 px-3.5 sm:px-4 shadow-2xl ${
          darkMode ? "border-slate-800/90 bg-slate-950/75" : "border-slate-200/90 bg-white/80"
        } ${className}`}
        style={{ height: panelHeight }}
        role="toolbar"
        aria-label="Control Room Dock"
      >
        {items.map((item, index) => (
          <DockItem
            key={index}
            onClick={item.onClick}
            className={item.className}
            mouseX={mouseX}
            spring={spring}
            distance={distance}
            magnification={magnification}
            baseItemSize={baseItemSize}
            active={item.active}
            badge={item.badge}
            darkMode={darkMode}
            reducedMotion={reducedMotion}
          >
            <DockIcon>{item.icon}</DockIcon>
            <DockLabel>{item.label}</DockLabel>
          </DockItem>
        ))}
      </motion.div>
    </motion.div>
  );
}

export default MagnificationDock;
