'use client';

import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Cpu,
  Key,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Zap,
} from 'lucide-react';
import { AppShell } from '@/components/layout/app-shell';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { getActivity, getReady, getUsage, type ApiUsage } from '@/lib/api';

export default function UsagePage() {
  const [usage, setUsage] = useState<ApiUsage | null>(null);
  const [readyInfo, setReadyInfo] = useState<{ status: string; persistence_mode: string; database_reachable: boolean } | null>(null);
  const [activityItems, setActivityItems] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadUsage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [uRes, rRes, aRes] = await Promise.allSettled([getUsage(), getReady(), getActivity()]);
      if (uRes.status === 'fulfilled') {
        setUsage(uRes.value);
      } else {
        setError(uRes.reason instanceof Error ? uRes.reason.message : 'Unable to fetch /v1/usage telemetry.');
      }
      if (rRes.status === 'fulfilled') {
        setReadyInfo(rRes.value);
      }
      if (aRes.status === 'fulfilled') {
        setActivityItems(aRes.value.items ?? []);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsage();
  }, [loadUsage]);

  const providers = usage?.ai_summary?.providers ?? {};
  const providerEntries = Object.entries(providers);
  const activeProviders = providerEntries.filter(([, meta]) => meta.configured);
  const totalCalls = providerEntries.reduce((sum, [, meta]) => sum + (meta.total_calls ?? 0), 0);
  const totalErrorsToday = providerEntries.reduce((sum, [, meta]) => sum + (meta.errors_today ?? 0), 0);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col gap-4 rounded-2xl border border-border/60 bg-card p-5 sm:flex-row sm:items-center sm:justify-between shadow-sm">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary/15 text-primary">
              <Cpu className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white">
                Usage & Free-Tier Telemetry Hub
              </h1>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Live telemetry from /v1/usage & /ready · Strict $0.00 free-tier provider chain
              </p>
            </div>
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadUsage()}
            disabled={loading}
            className="h-9 self-start rounded-xl border-border bg-background-elevated text-xs text-foreground hover:bg-muted/40 sm:self-auto"
          >
            <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Refreshing...' : 'Refresh Metrics'}
          </Button>
        </div>

        {error && (
          <div className="flex items-center gap-2 rounded-2xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-3">
          <Card className="rounded-2xl border border-border/60 bg-card">
            <CardContent className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  AI Invocations Today
                </span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <Sparkles className="h-4 w-4" />
                </span>
              </div>
              <div className="mt-4 flex items-baseline gap-2">
                <span className="text-3xl font-extrabold tracking-tight text-white">
                  {usage ? usage.ai_requests_today.toLocaleString() : '—'}
                </span>
                <span className="text-xs text-muted-foreground">
                  {totalCalls.toLocaleString()} total session calls
                </span>
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                Jobs: {usage?.processing_jobs ?? 0} · Translations: {usage?.translation_requests ?? 0} · Exports: {usage?.drive_exports ?? 0}
              </p>
            </CardContent>
          </Card>

          <Card className="rounded-2xl border border-border/60 bg-card">
            <CardContent className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Configured Free Providers
                </span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <Zap className="h-4 w-4" />
                </span>
              </div>
              <div className="mt-4 flex items-baseline gap-2">
                <span className="text-3xl font-extrabold tracking-tight text-white">
                  {usage ? `${activeProviders.length} / ${providerEntries.length}` : '—'}
                </span>
                <span className="text-xs text-emerald-400">Free Plan</span>
              </div>
              <p className="mt-2 text-xs text-muted-foreground truncate">
                Chain: {(usage?.ai_summary?.active_chains?.chat_priority ?? ['gemini', 'groq', 'openrouter', 'cohere', 'cloudflare']).join(' -> ')}
              </p>
            </CardContent>
          </Card>

          <Card className="rounded-2xl border border-border/60 bg-card">
            <CardContent className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Backend & DB Readiness
                </span>
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400">
                  <ShieldCheck className="h-4 w-4" />
                </span>
              </div>
              <div className="mt-4 flex items-baseline gap-2">
                <span className="text-3xl font-extrabold tracking-tight text-emerald-400">
                  {readyInfo?.status?.toUpperCase() || (usage ? 'ONLINE' : '—')}
                </span>
                <span className="text-xs font-medium text-muted-foreground">
                  {totalErrorsToday} errors today
                </span>
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                Persistence: {readyInfo?.persistence_mode ?? 'unknown'} · DB reachable: {readyInfo?.database_reachable ? 'Yes' : 'Unknown'}
              </p>
            </CardContent>
          </Card>
        </div>

        <div className="rounded-2xl border border-border/60 bg-card p-5">
          <div className="flex items-center justify-between border-b border-border/40 pb-4">
            <div className="flex items-center gap-2">
              <Key className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-bold text-white">Server Provider Registry (Secrets Redacted)</h2>
            </div>
            <span className="rounded-lg bg-background-elevated px-2 py-0.5 text-[11px] font-semibold text-muted-foreground">
              {activeProviders.length} of {providerEntries.length} Configured
            </span>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border/40 text-[11px] text-muted-foreground font-semibold uppercase tracking-wider">
                  <th className="pb-3 pl-2">Provider</th>
                  <th className="pb-3">Calls Today</th>
                  <th className="pb-3">Errors Today</th>
                  <th className="pb-3">Status</th>
                  <th className="pb-3 pr-2 text-right">Last Used</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/30 font-mono">
                {providerEntries.map(([name, meta]) => (
                  <tr key={name} className="hover:bg-muted/30 transition-colors">
                    <td className="py-3.5 pl-2 font-bold uppercase text-primary">{name}</td>
                    <td className="py-3.5 text-foreground">{meta.calls_today}</td>
                    <td className="py-3.5 text-muted-foreground">{meta.errors_today}</td>
                    <td className="py-3.5">
                      <Badge
                        className={`text-[10px] font-sans font-semibold ${
                          meta.configured && meta.status === 'active'
                            ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                            : 'border-amber-500/30 bg-amber-500/10 text-amber-400'
                        }`}
                      >
                        {meta.configured ? (
                          <span className="inline-flex items-center gap-1">
                            <CheckCircle2 className="h-3 w-3" /> {meta.status} (Masked)
                          </span>
                        ) : (
                          'unconfigured'
                        )}
                      </Badge>
                    </td>
                    <td className="py-3.5 pr-2 text-right font-sans text-muted-foreground">
                      {meta.last_used ? new Date(meta.last_used).toLocaleTimeString() : 'Not used in window'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-2xl border border-border/60 bg-card p-5">
          <div className="flex items-center justify-between border-b border-border/40 pb-4">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-bold text-white">Recent Backend Activity Stream</h2>
            </div>
            <span className="text-xs text-muted-foreground">/v1/activity</span>
          </div>

          <div className="mt-4 space-y-2 text-xs">
            {activityItems.length === 0 ? (
              <p className="text-muted-foreground">No recent backend activity events recorded yet.</p>
            ) : (
              activityItems.slice(0, 8).map((item, idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between rounded-xl border border-border/40 bg-background-elevated px-3.5 py-2.5"
                >
                  <span className="text-foreground truncate">
                    {String(item.action || item.event || item.stage || item.message || JSON.stringify(item))}
                  </span>
                  <span className="font-mono text-[11px] text-muted-foreground shrink-0 ml-3">
                    {item.created_at ? new Date(String(item.created_at)).toLocaleTimeString() : 'Live'}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
