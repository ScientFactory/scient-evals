// Only synthetic page numbers are accepted. No paths, network or shell.
import { readFileSync } from "node:fs";

export default function (pi) {
  const pages = JSON.parse(readFileSync(process.env.STUDY_PAGES, "utf8"));
  pi.on("tool_call", async (event) => {
    if (event.toolName !== "paper_page") return { block: true, reason: "Study pages only" };
  });
  pi.registerTool({
    name: "paper_page",
    label: "Study page",
    description: "Read one numbered page from the study. Follow references by calling again.",
    parameters: pi.zod.object({ page: pi.zod.number().int() }),
    async execute(id, { page }) {
      const text = pages[page] ?? "No such page.";
      return { content: [{ type: "text", text }], details: { page } };
    },
  });
}
