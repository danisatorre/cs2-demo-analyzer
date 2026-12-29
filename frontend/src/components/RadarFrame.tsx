import { type ReactNode, useEffect, useRef, useState } from "react";
import { type Level, radarImage } from "../api";
import { heatColor } from "../density";

export const LEVEL_NAMES = { upper: "Nivel superior", lower: "Nivel inferior" };

interface Props {
  map: string;
  level: Level;
  caption?: string;
  heat?: { grid: Float32Array; size: number; peak: number };
  /** Contenido SVG en coordenadas de 0 a 1000. */
  children?: ReactNode;
}

/** Radar con una capa de calor opcional y marcas encima. */
export function RadarFrame({ map, level, caption, heat, children }: Props) {
  const [image, setImage] = useState<string>();
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    let current = true;
    radarImage(map, level).then(
      (url) => current && setImage(url),
      () => {},
    );
    return () => {
      current = false;
    };
  }, [map, level]);

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context || !heat) return;
    const pixels = context.createImageData(heat.size, heat.size);
    heat.grid.forEach((value, i) => pixels.data.set(heatColor(value / heat.peak), i * 4));
    context.putImageData(pixels, 0, 0);
  }, [heat]);

  return (
    <figure className="radar">
      {caption && <figcaption>{caption}</figcaption>}
      <div className="radar-stack">
        {image && <img src={image} alt="" />}
        {heat && <canvas ref={canvas} width={heat.size} height={heat.size} />}
        <svg viewBox="0 0 1000 1000">{children}</svg>
      </div>
    </figure>
  );
}
