// ndemo hook (NDEMO_ROUTES): signs the demo account in, answers the file picker with the
// demo book, and swaps ndemo's debug cursor for a plain pointer. Nothing is mocked.
import path from "node:path";

const APP = "http://localhost:3000";
const account = { username: process.env.DEMO_USER ?? "demo-reader", password: process.env.DEMO_PASSWORD ?? "local-demo-only" };
const pointer = encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M4 2l15 11.5-6.8.9L8.6 21z" fill="#14201b" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>`,
);

export default async function (context) {
  const login = await context.request.post(`${APP}/api/auth/login`, { data: account });
  if (!login.ok()) await context.request.post(`${APP}/api/auth/register`, { data: account });

  await context.addInitScript((svg) => {
    localStorage.setItem("rail", "closed");
    const css = `#ndemo-cursor{width:30px!important;height:30px!important;border:0!important;border-radius:0!important;box-shadow:none!important;
      background:url("data:image/svg+xml,${svg}") 0 0/contain no-repeat!important;transform:translate(-4px,-2px)!important;filter:drop-shadow(0 3px 4px rgb(0 0 0/.35))}
      #ndemo-cursor.clicking{transform:translate(-4px,-2px) scale(.8)!important}#ndemo-highlight{display:none!important}`;
    document.addEventListener("DOMContentLoaded", () => {
      document.head.append(Object.assign(document.createElement("style"), { textContent: css }));
    });
  }, pointer);

  for (const page of context.pages())
    page.on("filechooser", (f) => f.setFiles(path.resolve(process.env.DEMO_BOOK)));
}
