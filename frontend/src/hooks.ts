import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Job } from "./api";

const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** Carga datos y descarta respuestas que llegan tarde. Mantiene lo anterior mientras recarga. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let current = true;
    load().then(
      (value) => {
        if (!current) return;
        setData(value);
        setError(null);
      },
      (reason) => current && setError(message(reason)),
    );
    return () => {
      current = false;
    };
  }, [...deps, version]);
  return { data, error, reload: useCallback(() => setVersion((v) => v + 1), []) };
}

/** Página actual, guardada en el # de la dirección: /partidas/3/duelos. */
export function useRoute(): string[] {
  const read = () => location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const update = () => {
      const next = read();
      // Al pasar de una ronda a otra se sigue mirando el mismo sitio de la página.
      setRoute((previous) => {
        if (previous.slice(0, 3).join() !== next.slice(0, 3).join()) window.scrollTo(0, 0);
        return next;
      });
    };
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return route;
}

export interface Imports {
  jobs: Job[];
  problems: string[];
  add: (paths: string[]) => Promise<void>;
  pick: (choose: () => Promise<string[]>) => Promise<void>;
  cancel: (id: number) => Promise<void>;
  clear: () => Promise<void>;
}

const active = (job: Job) => job.status === "queued" || job.status === "running";

/** Cola de importación. Solo consulta el progreso mientras hay trabajo pendiente. */
export function useImports(onImported: () => void): Imports {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const finished = useRef<Set<number> | null>(null);
  const notify = useRef(onImported);
  notify.current = onImported;

  const refresh = useCallback(async () => {
    const list = await api.jobs();
    const done = list.filter((job) => job.status === "done").map((job) => job.id);
    if (finished.current && done.some((id) => !finished.current!.has(id))) notify.current();
    finished.current = new Set(done);
    setJobs(list);
  }, []);

  const attempt = useCallback(
    async (action: () => Promise<unknown>) => {
      try {
        await action();
        await refresh();
      } catch (error) {
        setProblems([message(error)]);
      }
    },
    [refresh],
  );

  useEffect(() => void attempt(async () => {}), [attempt]);

  const working = jobs.some(active);
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => void attempt(async () => {}), 400);
    return () => clearInterval(timer);
  }, [working, attempt]);

  const add = useCallback(
    (paths: string[]) =>
      attempt(async () => {
        setProblems([]);
        if (paths.length === 0) return;
        const { rejected } = await api.addImports(paths);
        setProblems(rejected.map((r) => `${r.path.split(/[\\/]/).pop()}: ${r.reason}`));
      }),
    [attempt],
  );

  useEffect(() => {
    const dropped = (event: Event) => {
      const paths = (event as CustomEvent<string[]>).detail;
      if (paths.length === 0) setProblems(["No se pudo leer lo que has soltado. Prueba con «Elegir demos»."]);
      else void add(paths);
    };
    addEventListener("demos-dropped", dropped);
    return () => removeEventListener("demos-dropped", dropped);
  }, [add]);

  return {
    jobs,
    problems,
    add,
    pick: (choose) =>
      choose().then(add, (error) => {
        setProblems([message(error)]);
      }),
    cancel: (id) => attempt(() => api.cancelImport(id)),
    clear: () =>
      attempt(async () => {
        setProblems([]);
        await api.clearImports();
      }),
  };
}

/** Si se está arrastrando algo sobre la ventana. */
export function useDragging(): boolean {
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    let depth = 0;
    const hasFiles = (e: DragEvent) => e.dataTransfer?.types.includes("Files");
    const enter = (e: DragEvent) => {
      if (hasFiles(e)) setDragging(++depth > 0);
    };
    const leave = (e: DragEvent) => {
      if (hasFiles(e)) setDragging(--depth > 0);
    };
    const over = (e: DragEvent) => e.preventDefault();
    const end = (e: DragEvent) => {
      e.preventDefault();
      depth = 0;
      setDragging(false);
    };
    document.addEventListener("dragenter", enter);
    document.addEventListener("dragleave", leave);
    document.addEventListener("dragover", over);
    document.addEventListener("drop", end);
    return () => {
      document.removeEventListener("dragenter", enter);
      document.removeEventListener("dragleave", leave);
      document.removeEventListener("dragover", over);
      document.removeEventListener("drop", end);
    };
  }, []);
  return dragging;
}
