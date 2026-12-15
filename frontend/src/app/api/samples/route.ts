import { NextResponse } from "next/server";
import { readdir } from "node:fs/promises";
import path from "node:path";

export const dynamic = "force-dynamic";

const IMAGE_EXTENSIONS = new Set([".jpg", ".jpeg", ".png", ".webp", ".gif"]);

export interface SampleImageItem {
  name: string;
  url: string;
}

export async function GET() {
  const samplesDir = path.join(process.cwd(), "public", "samples");

  try {
    const entries = await readdir(samplesDir, { withFileTypes: true });
    const samples: SampleImageItem[] = entries
      .filter((entry) => {
        if (!entry.isFile()) return false;
        const ext = path.extname(entry.name).toLowerCase();
        return IMAGE_EXTENSIONS.has(ext);
      })
      .sort((a, b) => a.name.localeCompare(b.name))
      .map((entry) => ({
        name: entry.name,
        url: `/samples/${encodeURIComponent(entry.name)}`,
      }));

    return NextResponse.json({ samples });
  } catch {
    return NextResponse.json({ samples: [] });
  }
}
