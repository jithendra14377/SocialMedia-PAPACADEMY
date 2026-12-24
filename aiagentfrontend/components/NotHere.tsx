import Link from "next/link";
import { Compass } from "lucide-react";

/** Shown inside a portal when an address does not exist: the menu stays, with a way back. */
export function NotHere({ home }: { home: string }) {
  return (
    <div className="sf-panel grid min-h-80 place-items-center p-8 text-center">
      <div>
        <Compass className="mx-auto h-12 w-12 text-purple-300" />
        <h1 className="mt-3 text-2xl font-bold">This page does not exist</h1>
        <p className="mt-2 text-sm text-violet-200/70">The link may be old. Use the menu, or go back to the start.</p>
        <Link href={home} className="sf-btn mt-5 inline-block px-5 py-2.5 text-sm">Go to the dashboard</Link>
      </div>
    </div>
  );
}
