import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { format, subDays, startOfDay } from 'date-fns';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Calendar } from '@/components/ui/calendar';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import {
  MapPin, Calendar as CalendarIcon, Filter, RefreshCw, Star, Eye, Store, User
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

const VisitReports = ({ apiPrefix = '/api/admin' }) => {
  const base = `${BACKEND_URL}${apiPrefix}`;
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [dateFrom, setDateFrom] = useState(subDays(new Date(), 30));
  const [dateTo, setDateTo] = useState(new Date());
  const [headFilter, setHeadFilter] = useState('all');
  const [heads, setHeads] = useState([]);
  const [selectedVisit, setSelectedVisit] = useState(null);
  const [visitDetail, setVisitDetail] = useState(null);

  useEffect(() => { fetchHeads(); }, []);
  useEffect(() => { fetchReport(); }, [dateFrom, dateTo, headFilter]);

  const fetchHeads = async () => {
    try {
      const res = await axios.get(`${base}/users`);
      setHeads(Array.isArray(res.data) ? res.data.filter(u => u.role === 'head') : res.data);
    } catch (e) { console.error(e); }
  };

  const fetchReport = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.append('date_from', format(dateFrom, 'yyyy-MM-dd'));
      params.append('date_to', format(dateTo, 'yyyy-MM-dd'));
      if (headFilter !== 'all') params.append('retail_head_id', headFilter);
      const res = await axios.get(`${base}/visit-reports?${params}`);
      setReport(res.data);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  }, [base, dateFrom, dateTo, headFilter]);

  const openDetail = async (visit) => {
    setSelectedVisit(visit);
    try {
      const res = await axios.get(`${base}/visit-detail/${visit.id}`);
      setVisitDetail(res.data);
    } catch (e) { toast.error('Failed to load visit detail'); }
  };

  const today = startOfDay(new Date());

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-semibold">Store Visit Reports</h2>
          <p className="text-sm text-muted-foreground">Retail head visit history and checklist ratings</p>
        </div>
        <Button variant="outline" onClick={fetchReport}><RefreshCw className="w-4 h-4 mr-2" />Refresh</Button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <Popover>
          <PopoverTrigger asChild>
            <Button variant="outline" size="sm" className="w-[150px] justify-start">
              <CalendarIcon className="mr-2 h-4 w-4" />{format(dateFrom, 'MMM dd')}
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-auto p-0" align="start">
            <Calendar mode="single" selected={dateFrom} onSelect={d => d && setDateFrom(d)} disabled={d => d > dateTo || d > today} />
          </PopoverContent>
        </Popover>
        <span className="text-sm text-muted-foreground">to</span>
        <Popover>
          <PopoverTrigger asChild>
            <Button variant="outline" size="sm" className="w-[150px] justify-start">
              <CalendarIcon className="mr-2 h-4 w-4" />{format(dateTo, 'MMM dd')}
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-auto p-0" align="start">
            <Calendar mode="single" selected={dateTo} onSelect={d => d && setDateTo(d)} disabled={d => d < dateFrom || d > today} />
          </PopoverContent>
        </Popover>
        <Select value={headFilter} onValueChange={setHeadFilter}>
          <SelectTrigger className="w-[200px]" data-testid="visit-head-filter">
            <SelectValue placeholder="All Retail Heads" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Retail Heads</SelectItem>
            {heads.map(h => <SelectItem key={h.id} value={h.id}>{h.name || h.email}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        <Card>
          <CardContent className="pt-4">
            <p className="text-xs text-muted-foreground">Total Visits</p>
            <p className="text-2xl font-bold">{report?.totalVisits || 0}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <p className="text-xs text-muted-foreground">Avg Rating</p>
            <p className="text-2xl font-bold text-primary">
              {report?.visits?.length ? (report.visits.reduce((s, v) => s + (v.averageRating || 0), 0) / report.visits.length).toFixed(1) : '-'}/10
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="pt-4">
            <p className="text-xs text-muted-foreground">Unique Stores Visited</p>
            <p className="text-2xl font-bold text-green-600">
              {new Set(report?.visits?.map(v => v.storeId)).size || 0}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Monthly Frequency */}
      {report?.frequency?.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Monthly Visit Frequency</CardTitle>
            <CardDescription>Visits per retail head per store by month</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b bg-muted/50">
                  <th className="text-left py-2 px-3">Retail Head</th>
                  <th className="text-left py-2 px-3">Store</th>
                  {[...new Set(report.frequency.flatMap(f => Object.keys(f.months)))].sort().map(m => (
                    <th key={m} className="text-center py-2 px-3">{m}</th>
                  ))}
                </tr></thead>
                <tbody>
                  {report.frequency.map((f, i) => (
                    <tr key={i} className="border-b">
                      <td className="py-2 px-3 text-xs">{f.retailHeadEmail}</td>
                      <td className="py-2 px-3 text-xs font-medium">{f.storeName}</td>
                      {[...new Set(report.frequency.flatMap(f => Object.keys(f.months)))].sort().map(m => (
                        <td key={m} className="text-center py-2 px-3 font-bold">{f.months[m] || '-'}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Visit List */}
      <Card>
        <CardHeader><CardTitle className="text-lg">Recent Visits</CardTitle></CardHeader>
        <CardContent>
          {loading ? (
            <div className="text-center py-8 text-muted-foreground">Loading...</div>
          ) : !report?.visits?.length ? (
            <div className="text-center py-8 text-muted-foreground">
              <MapPin className="w-12 h-12 mx-auto mb-3 opacity-50" /><p>No visits found</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-testid="visits-table">
                <thead><tr className="border-b bg-muted/50">
                  <th className="text-left py-2 px-3">Date</th>
                  <th className="text-left py-2 px-3">Retail Head</th>
                  <th className="text-left py-2 px-3">Store</th>
                  <th className="text-center py-2 px-3">Avg Rating</th>
                  <th className="text-center py-2 px-3">Action</th>
                </tr></thead>
                <tbody>
                  {report.visits.map(v => (
                    <tr key={v.id} className="border-b hover:bg-muted/30 cursor-pointer" onClick={() => openDetail(v)}>
                      <td className="py-2 px-3">{v.date}</td>
                      <td className="py-2 px-3 text-xs">{v.retailHeadEmail}</td>
                      <td className="py-2 px-3 font-medium">{v.storeName}</td>
                      <td className="text-center py-2 px-3">
                        <span className={`font-bold ${v.averageRating >= 7 ? 'text-green-600' : v.averageRating >= 4 ? 'text-yellow-600' : 'text-red-600'}`}>
                          {v.averageRating || '-'}/10
                        </span>
                      </td>
                      <td className="text-center py-2 px-3">
                        <Button size="sm" variant="outline"><Eye className="w-3 h-3 mr-1" />View</Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Visit Detail Dialog */}
      <Dialog open={!!selectedVisit} onOpenChange={() => { setSelectedVisit(null); setVisitDetail(null); }}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="visit-detail-dialog">
          <DialogHeader>
            <DialogTitle>{visitDetail?.storeName} — Visit Report</DialogTitle>
            <DialogDescription>{visitDetail?.date} by {visitDetail?.retailHeadEmail}</DialogDescription>
          </DialogHeader>
          {visitDetail && (
            <div className="space-y-4">
              {visitDetail.storefrontPhoto && (
                <div>
                  <Label className="text-xs text-muted-foreground">Storefront Photo</Label>
                  <img src={visitDetail.storefrontPhoto} alt="Storefront" className="w-full max-h-48 object-contain rounded-lg border mt-1" />
                </div>
              )}
              <div className="flex items-center gap-2">
                <Star className="w-5 h-5 text-yellow-500" />
                <span className="text-lg font-bold">Average: {visitDetail.averageRating}/10</span>
              </div>
              <div className="space-y-3">
                {visitDetail.ratings?.map((r, i) => (
                  <Card key={i}>
                    <CardContent className="py-3">
                      <div className="flex justify-between items-start">
                        <div className="flex-1">
                          <span className="font-medium">{r.checklistTitle}</span>
                          {r.comment && <p className="text-xs text-muted-foreground mt-1">{r.comment}</p>}
                          {r.photo && <img src={r.photo} alt="Rating" className="h-16 mt-2 rounded border object-contain" />}
                        </div>
                        <span className={`text-xl font-bold ${r.rating >= 7 ? 'text-green-600' : r.rating >= 4 ? 'text-yellow-600' : 'text-red-600'}`}>
                          {r.rating}/10
                        </span>
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

// Suppress toast import warning - used in openDetail
const toast = { error: (m) => console.error(m) };

export default VisitReports;
