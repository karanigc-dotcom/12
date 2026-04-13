import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { Megaphone, Info, AlertTriangle, AlertCircle, CheckCircle, Loader2 } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SEVERITY = {
  info: { bg: 'bg-blue-50 border-blue-200', text: 'text-blue-700', badge: 'bg-blue-100 text-blue-700', icon: Info },
  important: { bg: 'bg-yellow-50 border-yellow-200', text: 'text-yellow-700', badge: 'bg-yellow-100 text-yellow-700', icon: AlertTriangle },
  urgent: { bg: 'bg-red-50 border-red-200', text: 'text-red-700', badge: 'bg-red-100 text-red-700', icon: AlertCircle },
};

const NewsflashBanner = () => {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [acking, setAcking] = useState(null);

  const fetchAlerts = useCallback(async () => {
    try { const r = await axios.get(`${API}/newsflash`); setAlerts(r.data); }
    catch (err) { devLog("Fetch error:", err.message); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { fetchAlerts(); }, [fetchAlerts]);

  const handleAcknowledge = async (id) => {
    setAcking(id);
    try {
      await axios.post(`${API}/newsflash/acknowledge`, { newsflashId: id });
      setAlerts(prev => prev.map(a => a.id === id ? { ...a, acknowledged: true } : a));
      toast.success('Marked as read');
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setAcking(null); }
  };

  if (loading || alerts.length === 0) return null;

  const unread = alerts.filter(a => !a.acknowledged);

  return (
    <div className="space-y-2 mb-4" data-testid="newsflash-banner">
      {unread.length > 0 && (
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Megaphone className="w-4 h-4 text-primary" />
          <span>NEWSFLASH</span>
          <span className="px-1.5 py-0.5 text-xs rounded-full bg-red-100 text-red-700">{unread.length} new</span>
        </div>
      )}
      {alerts.map(a => {
        const s = SEVERITY[a.severity] || SEVERITY.info;
        const Icon = s.icon;
        return (
          <Card key={a.id} className={`${s.bg} border ${a.acknowledged ? 'opacity-60' : ''}`}>
            <CardContent className="py-3">
              <div className="flex items-start justify-between gap-3">
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    {!a.acknowledged && <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />}
                    <Icon className={`w-4 h-4 ${s.text}`} />
                    <span className={`text-xs uppercase font-bold ${s.text}`}>{a.severity}</span>
                    <span className="font-semibold text-sm">{a.title}</span>
                  </div>
                  <p className="text-sm mt-1">{a.message}</p>
                </div>
                {a.requiresAcknowledgement && (
                  a.acknowledged ? (
                    <span className="flex items-center gap-1 text-xs text-green-600"><CheckCircle className="w-3 h-3" />Read</span>
                  ) : (
                    <Button size="sm" variant="outline" onClick={() => handleAcknowledge(a.id)} disabled={acking === a.id}
                      className={`whitespace-nowrap ${a.severity === 'urgent' ? 'border-red-300 text-red-700' : ''}`}>
                      {acking === a.id ? <Loader2 className="w-3 h-3 animate-spin" /> : 'Mark as Read'}
                    </Button>
                  )
                )}
              </div>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
};

export default NewsflashBanner;
