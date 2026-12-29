import { useState } from "react";
import { api } from "../api";
import { mapName } from "../format";
import { Notice } from "./Notice";

/** Aviso que ocupa el lugar del mapa mientras no se han descargado los radares. */
export function DownloadRadars({ map, onDone }: { map: string; onDone: () => void }) {
  const [state, setState] = useState<"idle" | "working">("idle");
  const [error, setError] = useState<string | null>(null);
  const start = () => {
    setState("working");
    setError(null);
    api
      .downloadMap(map)
      .then(onDone, (reason: Error) => setError(reason.message))
      .finally(() => setState("idle"));
  };
  return (
    <section className="empty">
      <h2>Falta el radar de {mapName(map)}</h2>
      <p>
        Se descargan los radares de todos los mapas, unos 3 MB, desde el proyecto awpy-data en GitHub. Después el mapa
        funciona sin conexión.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      <button className="primary" onClick={start} disabled={state === "working"}>
        {state === "working" ? "Descargando…" : "Descargar radares"}
      </button>
    </section>
  );
}
