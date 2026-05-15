/**
 * TelegramLinkButton — self-service "Link my Telegram" for any logged-in
 * operational user. Polls the backend to detect when the link completes,
 * then disappears (one-shot). Users cannot unlink themselves; that's an
 * admin-only action.
 */
import { useState, useEffect, useRef, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from '@/components/ui/dialog';
import { Send, ExternalLink, Copy, CheckCircle2, Loader2 } from 'lucide-react';
import { toast } from 'sonner';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TelegramLinkButton = ({ size = 'sm', variant = 'outline', className = '' }) => {
  const [status, setStatus] = useState({ loading: true, eligible: true, linked: false });
  const [dialogOpen, setDialogOpen] = useState(false);
  const [codeInfo, setCodeInfo] = useState(null);
  const [issuing, setIssuing] = useState(false);
  const pollRef = useRef(null);

  // Initial probe — tells us whether the user is already linked (button hides)
  // or not (button shows). Uses the same self-service endpoint; we ignore the
  // generated code here and only re-issue when the user clicks the button.
  const probe = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API}/telegram/my-link-code`);
      if (data?.linked) {
        setStatus({ loading: false, eligible: true, linked: true });
      } else {
        setStatus({ loading: false, eligible: true, linked: false });
      }
    } catch (e) {
      // 403 → role not eligible (e.g. plain promoter). Just hide the button.
      const eligible = e.response?.status !== 403;
      setStatus({ loading: false, eligible, linked: false });
    }
  }, []);

  useEffect(() => { probe(); }, [probe]);

  // While the dialog is open, poll every 4s — as soon as the user finishes
  // linking on Telegram, the button vanishes and the dialog flips to success.
  useEffect(() => {
    if (!dialogOpen) {
      if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
      return;
    }
    pollRef.current = setInterval(async () => {
      try {
        const { data } = await axios.get(`${API}/telegram/my-link-code`);
        if (data?.linked) {
          setStatus({ loading: false, eligible: true, linked: true });
          setCodeInfo((prev) => prev ? { ...prev, linked: true } : prev);
          toast.success('Telegram linked successfully');
          clearInterval(pollRef.current);
          pollRef.current = null;
        }
      } catch (err) {
        // Polling errors (network blip, 401) are non-fatal — keep trying.
        if (process.env.NODE_ENV !== 'production') {
          // eslint-disable-next-line no-console
          console.debug('Telegram link-status poll failed (will retry):', err.message);
        }
      }
    }, 4000);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [dialogOpen]);

  const openLink = async () => {
    setIssuing(true);
    try {
      const { data } = await axios.get(`${API}/telegram/my-link-code`);
      if (data?.linked) {
        setStatus({ loading: false, eligible: true, linked: true });
        return;
      }
      setCodeInfo(data);
      setDialogOpen(true);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Could not generate link code');
    } finally {
      setIssuing(false);
    }
  };

  const copyCode = () => {
    if (!codeInfo?.code) return;
    navigator.clipboard.writeText(codeInfo.code);
    toast.success('Code copied');
  };

  // Hide entirely when already linked or role isn't eligible. This is the
  // one-shot behaviour: once linked, the button vanishes.
  if (status.loading || status.linked || !status.eligible) return null;

  return (
    <>
      <Button
        size={size}
        variant={variant}
        className={className}
        onClick={openLink}
        disabled={issuing}
        title="Link your Telegram to receive operational alerts"
        data-testid="link-telegram-btn"
      >
        {issuing ? <Loader2 className="w-4 h-4 animate-spin sm:mr-2" /> : <Send className="w-4 h-4 sm:mr-2" />}
        <span className="hidden sm:inline">Link Telegram</span>
      </Button>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="sm:max-w-md" data-testid="link-telegram-dialog">
          <DialogHeader>
            <DialogTitle>Link your Telegram</DialogTitle>
            <DialogDescription>
              Connect your Telegram account to receive task reminders, deadline alerts and escalations from Value Plus.
            </DialogDescription>
          </DialogHeader>

          {codeInfo?.linked ? (
            <div className="flex flex-col items-center text-center space-y-2 py-4">
              <CheckCircle2 className="w-10 h-10 text-green-600" />
              <p className="font-semibold">Linked successfully</p>
              <p className="text-xs text-muted-foreground">You'll receive alerts here from now on.</p>
              <Button size="sm" onClick={() => setDialogOpen(false)} data-testid="link-telegram-done">Done</Button>
            </div>
          ) : codeInfo ? (
            <div className="space-y-4">
              <div className="bg-muted/30 rounded p-3 text-center font-mono text-xl tracking-widest"
                   data-testid="link-telegram-code">
                {codeInfo.code}
              </div>

              <Button
                className="w-full"
                onClick={() => window.open(codeInfo.deepLink, '_blank', 'noopener,noreferrer')}
                data-testid="link-telegram-open-btn"
              >
                <ExternalLink className="w-4 h-4 mr-2" />
                Open Telegram &amp; link automatically
              </Button>

              <div className="text-xs text-muted-foreground space-y-1">
                <p>Tapping the button opens <b>@{codeInfo.botUsername}</b> in Telegram. Press <b>Start</b> there and you'll be linked instantly — no typing required.</p>
                <p className="pt-1">If the button doesn't work, open Telegram → search <b>@{codeInfo.botUsername}</b> → send: <code className="bg-muted px-1 rounded">/link {codeInfo.code}</code></p>
                <p className="pt-1 italic">Code expires in 30 minutes · single use</p>
              </div>

              <div className="flex items-center gap-2 pt-1 border-t">
                <Loader2 className="w-3 h-3 animate-spin text-muted-foreground" />
                <span className="text-xs text-muted-foreground">Waiting for you to finish in Telegram…</span>
                <Button
                  size="sm" variant="ghost" className="ml-auto h-7"
                  onClick={copyCode}
                  data-testid="link-telegram-copy-code"
                >
                  <Copy className="w-3 h-3 mr-1" />Copy code
                </Button>
              </div>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </>
  );
};

export default TelegramLinkButton;
