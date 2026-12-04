// The sidebar: who you are (verified or not), what the store remembers about
// your taste, sample questions to click, and a "New session" button.
// The same panel is shown beside the chat on wide screens and in a slide-out
// drawer on phones (see chat.tsx).

import { MessageSquarePlus, ShieldCheck, ShieldQuestion, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Preferences, SessionInfo } from "@/lib/types";

type Props = {
  session: SessionInfo | null; // null until loaded
  sessionFailed: boolean;      // true if the backend couldn't be reached
  samples: string[];
  busy: boolean;               // a reply is on its way: buttons wait
  onAsk: (question: string) => void;
  onNewSession: () => void;
};

export function SessionPanel({ session, sessionFailed, samples, busy, onAsk, onNewSession }: Props) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 space-y-6 overflow-y-auto p-4">
        <Section title="Your account">
          <Account session={session} failed={sessionFailed} />
        </Section>

        <Section title="Your taste">
          {session ? (
            <Taste preferences={session.preferences} />
          ) : (
            <Muted>{sessionFailed ? "Not available right now." : "Loading…"}</Muted>
          )}
        </Section>

        {samples.length > 0 && (
          <Section title="Try asking">
            <ul className="space-y-1.5">
              {samples.map((q) => (
                <li key={q}>
                  <Button
                    variant="outline"
                    disabled={busy}
                    onClick={() => onAsk(q)}
                    // h-auto + whitespace-normal: let long questions wrap onto two lines
                    className="h-auto w-full justify-start py-2 text-left text-[13px] leading-snug font-normal whitespace-normal"
                  >
                    {q}
                  </Button>
                </li>
              ))}
            </ul>
          </Section>
        )}
      </div>

      <div className="border-t p-4">
        <Button variant="secondary" className="w-full" disabled={busy} onClick={onNewSession}>
          <MessageSquarePlus />
          New session
        </Button>
        <p className="mt-2 text-center text-xs text-muted-foreground">
          Clears this chat and signs you out.
        </p>
      </div>
    </div>
  );
}

function Account({ session, failed }: { session: SessionInfo | null; failed: boolean }) {
  if (!session) {
    return <Muted>{failed ? "Can't reach the server." : "Loading…"}</Muted>;
  }
  if (session.verified) {
    return (
      <div className="space-y-1.5">
        <Badge>
          <ShieldCheck data-icon="inline-start" />
          Verified
        </Badge>
        <p className="text-sm">Customer #{session.customer_id}</p>
      </div>
    );
  }
  return (
    <div className="space-y-1.5">
      <Badge variant="outline">
        <ShieldQuestion data-icon="inline-start" />
        Not verified
      </Badge>
      <Muted>
        To see your purchases, tell me your customer ID, email or phone number.
      </Muted>
    </div>
  );
}

function Taste({ preferences: p }: { preferences: Preferences }) {
  // Only show what the store actually knows.
  const rows = [
    ["Favorite genre", p.favorite_genre],
    ["Favorite artist", p.favorite_artist],
    ["Recently explored artist", p.recent_artist],
    ["Recently explored genre", p.recent_genre],
  ].filter((row): row is [string, string] => Boolean(row[1]));

  if (rows.length === 0 && p.liked_songs.length === 0) {
    return (
      <Muted>
        <Sparkles className="mr-1 inline size-3.5 align-[-2px]" />
        Nothing yet. Tell me what you like and I&apos;ll remember it.
      </Muted>
    );
  }

  return (
    <dl className="space-y-2 text-sm">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
      {p.liked_songs.length > 0 && (
        <div>
          <dt className="text-xs text-muted-foreground">Liked songs</dt>
          <dd>
            <ul className="mt-0.5 list-disc space-y-0.5 pl-4">
              {p.liked_songs.map((song) => (
                <li key={song}>{song}</li>
              ))}
            </ul>
          </dd>
        </div>
      )}
    </dl>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Muted({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}
