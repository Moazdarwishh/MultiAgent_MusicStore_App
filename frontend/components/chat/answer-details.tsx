// The "How I answered" toggle under each reply. Closed by default; clicking
// it reveals which agent handled the question, the steps that ran, the
// database tools that were called, and whether you were verified.

"use client"; // the toggle reacts to clicks

import { ChevronRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { AnswerDetails as Details, Route } from "@/lib/types";

const ROUTE_LABELS: Record<Route, string> = {
  music: "Music agent",
  invoice: "Invoice agent",
  both: "Music and invoice agents",
  unclear: "Supervisor (asked you to clarify)",
};

// Friendly names for the backend's tools (backend/tools/*.py).
// An unknown name is shown as it is, so a new tool never breaks this.
const TOOL_LABELS: Record<string, string> = {
  get_albums_by_artist: "Albums by artist",
  get_tracks_by_artist: "Songs by artist",
  get_songs_by_genre: "Songs by genre",
  check_for_songs: "Song search",
  get_invoices_by_customer_sorted_by_date: "Invoices by date",
  get_invoices_sorted_by_unit_price: "Invoices by price",
  get_employee_by_invoice_and_customer: "Support rep for an invoice",
};

export function AnswerDetails({ details }: { details: Details }) {
  // An agent may call the same tool twice; list each tool once.
  const tools = [...new Set(details.tools_used)];

  return (
    <Collapsible className="mt-1.5">
      <CollapsibleTrigger className="group flex items-center gap-1 rounded-md px-1 py-0.5 text-xs text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none">
        {/* data-panel-open is set on the trigger by Base UI while open: it turns the arrow. */}
        <ChevronRight className="size-3.5 transition-transform group-data-panel-open:rotate-90 motion-reduce:transition-none" />
        How I answered
      </CollapsibleTrigger>

      {/* Base UI measures the content into --collapsible-panel-height, so the
          height can animate from 0 to the real size and back. */}
      <CollapsibleContent className="h-(--collapsible-panel-height) overflow-hidden transition-[height] duration-200 ease-out data-ending-style:h-0 data-starting-style:h-0 motion-reduce:transition-none">
        <dl className="mt-1.5 space-y-2.5 rounded-xl border bg-background px-3.5 py-3 text-[13px]">
          <Row label="Handled by">{ROUTE_LABELS[details.route] ?? details.route}</Row>

          {details.steps.length > 0 && (
            <Row label="Steps">
              <ol className="list-decimal space-y-0.5 pl-4">
                {details.steps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </Row>
          )}

          <Row label="Database tools">
            {tools.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {tools.map((tool) => (
                  // `title` shows the real function name when you hover.
                  <Badge key={tool} variant="secondary" title={tool}>
                    {TOOL_LABELS[tool] ?? tool}
                  </Badge>
                ))}
              </div>
            ) : (
              <span className="text-muted-foreground">None: answered without a lookup</span>
            )}
          </Row>

          <Row label="Account">
            {details.verified ? `Verified as customer #${details.customer_id}` : "Not verified"}
          </Row>
        </dl>
      </CollapsibleContent>
    </Collapsible>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[7.5rem_1fr] sm:gap-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0">{children}</dd>
    </div>
  );
}
