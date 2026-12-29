/** Lo que ofrece la ventana de escritorio. En un navegador normal no existe. */
interface Bridge {
  choose_demos(): Promise<string[]>;
  choose_folder(): Promise<string[]>;
}

declare global {
  interface Window {
    pywebview?: { api?: Bridge };
  }
}

function bridge(): Bridge {
  const api = window.pywebview?.api;
  if (!api?.choose_demos) throw new Error("Elegir archivos solo funciona en la ventana de la aplicación.");
  return api;
}

export const chooseDemos = async () => bridge().choose_demos();
export const chooseFolder = async () => bridge().choose_folder();
