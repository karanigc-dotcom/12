import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Mic, TrendingUp, SmilePlus, Meh, Frown, ListChecks, Clock, Filter, RotateCcw } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const SENTIMENT_CONFIG = {
  positive: { label: 'Positive', color: 'text-green-600', bg: 'bg-green-50', border: 'border-green-200', bar: 'bg-green-500', icon: SmilePlus },
  neutral: { label: 'Neutral', color: 'text-blue-600', bg: 'bg-blue-50', border: 'border-blue-200', bar: 'bg-blue-400', icon: Meh },
  negative: { label: 'Negative', color: 'text-red-600', bg: 'bg-red-50', border: 'border-red-200', bar: 'bg-red-500', icon: Frown },
};

const SentimentBar = ({ trend }) => {
  if (!trend || trend.length === 0) return <p className="text-xs text-muted-foreground text-center py-4">No trend data yet</p>;

  const maxVal = Math.max(...trend.map(d => d.positive + d.neutral + d.negative), 1);

  return (
    <div className="space-y-1">
      {trend.slice(-14).map((day) => {
        const total = day.positive + day.neutral + day.negative;
        return (
          <div key={day.date} className="flex items-center gap-2 text-xs">
            <span className="w-16 text-muted-foreground shrink-0">{day.date.slice(5)}</span>
            <div className="flex-1 flex h-4 rounded overflow-hidden bg-gray-100">
              {day.positive > 0 && (
                <div className="bg-green-500 transition-all" style={{ width: `${(day.positive / maxVal) * 100}%` }}
                  title={`${day.positive} positive`} />
              )}
              {day.neutral > 0 && (
                <div className="bg-blue-400 transition-all" style={{ width: `${(day.neutral / maxVal) * 100}%` }}
                  title={`${day.neutral} neutral`} />
              )}
              {day.negative > 0 && (
                <div className="bg-red-500 transition-all" style={{ width: `${(day.negative / maxVal) * 100}%` }}
                  title={`${day.negative} negative`} />
              )}
            </div>
            <span className="w-6 text-right text-muted-foreground">{total}</span>
          </div>
        );
      })}
      <div className="flex items-center gap-3 pt-1 justify-center text-[10px] text-muted-foreground">
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm bg-green-500" />Positive</span>
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm bg-blue-400" />Neutral</span>
        <span className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm bg-red-500" />Negative</span>
      </div>
    </div>
  );
};

const VoiceNotesDashboard = ({ filterOptions }) => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [storeFilter, setStoreFilter] = useState('all');
  const [headFilter, setHeadFilter] = useState('all');

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (dateFrom) params.append('date_from', dateFrom);
      if (dateTo) params.append('date_to', dateTo);
      if (storeFilter && storeFilter !== 'all') params.append('store_id', storeFilter);
      if (headFilter && headFilter !== 'all') params.append('retail_head_id', headFilter);
      const res = await axios.get(`${API}/leads/voice-notes-dashboard?${params}`);
      setData(res.data);
    } catch (err) {
      devLog('Failed to load voice notes dashboard:', err.message);
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo, storeFilter, headFilter]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const clearFilters = () => { setDateFrom(''); setDateTo(''); setStoreFilter('all'); setHeadFilter('all'); };
  const hasFilters = dateFrom || dateTo || storeFilter !== 'all' || headFilter !== 'all';

  if (loading && !data) return <div className="text-center py-8 text-muted-foreground">Loading voice notes...</div>;

  const sc = data?.sentimentCounts || {};
  const totalNotes = data?.totalNotes || 0;
  const positiveRate = totalNotes > 0 ? Math.round((sc.positive || 0) / totalNotes * 100) : 0;

  return (
    <div className="space-y-4" data-testid="voice-notes-dashboard">
      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Card data-testid="vn-total-card">
          <CardContent className="p-3 flex items-center gap-3">
            <div className="p-2 rounded-lg bg-purple-50"><Mic className="w-5 h-5 text-purple-600" /></div>
            <div>
              <div className="text-2xl font-bold">{totalNotes}</div>
              <div className="text-[10px] uppercase text-muted-foreground tracking-wider">Total Notes</div>
            </div>
          </CardContent>
        </Card>
        {Object.entries(SENTIMENT_CONFIG).map(([key, cfg]) => {
          const Icon = cfg.icon;
          return (
            <Card key={key} data-testid={`vn-${key}-card`}>
              <CardContent className="p-3 flex items-center gap-3">
                <div className={`p-2 rounded-lg ${cfg.bg}`}><Icon className={`w-5 h-5 ${cfg.color}`} /></div>
                <div>
                  <div className={`text-2xl font-bold ${cfg.color}`}>{sc[key] || 0}</div>
                  <div className="text-[10px] uppercase text-muted-foreground tracking-wider">{cfg.label}</div>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Filters */}
      <Card className="border-dashed" data-testid="vn-filters">
        <CardContent className="p-3">
          <div className="flex items-center gap-2 mb-2">
            <Filter className="w-4 h-4 text-muted-foreground" />
            <span className="text-xs font-semibold uppercase text-muted-foreground">Filters</span>
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={clearFilters} className="ml-auto h-7 text-xs">
                <RotateCcw className="w-3 h-3 mr-1" />Clear
              </Button>
            )}
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {filterOptions?.retailHeads && (
              <Select value={headFilter} onValueChange={setHeadFilter}>
                <SelectTrigger className="text-xs h-9" data-testid="vn-filter-head">
                  <SelectValue placeholder="Retail Head" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Heads</SelectItem>
                  {filterOptions.retailHeads.map((h) => (
                    <SelectItem key={h.id} value={h.id}>{h.email}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            {filterOptions?.stores && (
              <Select value={storeFilter} onValueChange={setStoreFilter}>
                <SelectTrigger className="text-xs h-9" data-testid="vn-filter-store">
                  <SelectValue placeholder="Store" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Stores</SelectItem>
                  {filterOptions.stores.map((s) => (
                    <SelectItem key={s.storeId} value={s.storeId}>{s.name || s.storeId}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)}
              className="text-xs h-9" placeholder="From" data-testid="vn-filter-from" />
            <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)}
              className="text-xs h-9" placeholder="To" data-testid="vn-filter-to" />
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Sentiment Trend */}
        <Card data-testid="vn-sentiment-trend">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <TrendingUp className="w-4 h-4" />
              Sentiment Trend
              {positiveRate > 0 && (
                <Badge variant="outline" className="text-[10px] ml-auto bg-green-50 text-green-700 border-green-200">
                  {positiveRate}% positive
                </Badge>
              )}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <SentimentBar trend={data?.sentimentTrend || []} />
          </CardContent>
        </Card>

        {/* Top Action Items */}
        <Card data-testid="vn-top-actions">
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <ListChecks className="w-4 h-4" />Top Action Items
            </CardTitle>
          </CardHeader>
          <CardContent>
            {(data?.topActions || []).length === 0 ? (
              <p className="text-xs text-muted-foreground text-center py-4">No action items yet</p>
            ) : (
              <div className="space-y-1.5">
                {(data?.topActions || []).slice(0, 10).map((item) => (
                  <div key={item.action} className="flex items-center gap-2 text-xs">
                    <span className="w-5 h-5 flex items-center justify-center rounded-full bg-muted text-muted-foreground text-[10px] font-medium shrink-0">
                      {item.count}
                    </span>
                    <span className="flex-1">{item.action}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Recent Voice Notes */}
      <Card data-testid="vn-recent-notes">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Clock className="w-4 h-4" />Recent Voice Notes ({(data?.recentNotes || []).length})
          </CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          {(data?.recentNotes || []).length === 0 ? (
            <p className="text-sm text-muted-foreground text-center py-8">No voice notes recorded yet. Managers and promoters can record call summaries from lead detail views.</p>
          ) : (
            <div className="divide-y">
              {(data?.recentNotes || []).map((note) => {
                const cfg = SENTIMENT_CONFIG[note.sentiment] || SENTIMENT_CONFIG.neutral;
                return (
                  <div key={`${note.leadId}-${note.timestamp}`} className="p-3 hover:bg-muted/30 transition-colors" data-testid={`vn-note-${note.leadId}`}>
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-medium text-sm">{note.customerName}</span>
                          <Badge variant="outline" className="text-[9px]">{note.storeName || note.storeId}</Badge>
                          <Badge className={`text-[9px] px-1.5 py-0 ${cfg.bg} ${cfg.color} ${cfg.border} border`}>
                            {note.sentiment}
                          </Badge>
                        </div>
                        {note.summary && (
                          <p className="text-xs mt-1">{note.summary}</p>
                        )}
                        {note.keyInsight && (
                          <p className="text-xs text-muted-foreground italic mt-0.5">Key: {note.keyInsight}</p>
                        )}
                        {note.actionItems?.length > 0 && (
                          <div className="flex flex-wrap gap-1 mt-1">
                            {note.actionItems.map((a) => (
                              <span key={a} className="text-[10px] px-1.5 py-0.5 bg-amber-50 text-amber-700 border border-amber-200 rounded">
                                {a}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                      <div className="text-right shrink-0">
                        <p className="text-[10px] text-muted-foreground">{note.userEmail}</p>
                        <p className="text-[10px] text-muted-foreground">{note.timestamp?.slice(0, 16).replace('T', ' ')}</p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
};

export default VoiceNotesDashboard;
