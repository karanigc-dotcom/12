import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Textarea } from '@/components/ui/textarea';
import { toast } from 'sonner';
import { compressImage } from '@/utils/imageCompression';
import { UserCheck, Camera, Clock, Save, Loader2 } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const PromoterAttendance = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [records, setRecords] = useState({});
  const fileRefs = useRef({});

  useEffect(() => { fetchData(); }, []);

  const fetchData = async () => {
    setLoading(true);
    try {
      const r = await axios.get(`${API}/manager/promoters-today`);
      setData(r.data);
      // Init records from existing attendance
      const init = {};
      r.data.promoters.forEach(p => {
        if (p.attendance) {
          init[p.id] = { present: p.attendance.present, weekOff: p.attendance.weekOff || false,
            timeIn: p.attendance.timeIn || '', photo: p.attendance.photo || null, reason: p.attendance.reason || '' };
        } else {
          init[p.id] = { present: true, weekOff: false, timeIn: '', photo: null, reason: '' };
        }
      });
      setRecords(init);
    } catch (e) { console.error(e); }
    finally { setLoading(false); }
  };

  const handlePhoto = async (pid, e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const compressed = await compressImage(file, { maxWidth: 800, maxHeight: 800, quality: 0.7 });
      setRecords(prev => ({ ...prev, [pid]: { ...prev[pid], photo: compressed } }));
    } catch { toast.error('Failed to process photo'); }
  };

  const handleSubmit = async () => {
    const recs = data.promoters.map(p => ({
      promoterId: p.id,
      present: records[p.id]?.present ?? true,
      weekOff: records[p.id]?.weekOff ?? false,
      timeIn: records[p.id]?.timeIn || null,
      photo: records[p.id]?.photo || null,
      reason: records[p.id]?.reason || null,
    }));
    setSubmitting(true);
    try {
      const r = await axios.post(`${API}/manager/promoter-attendance`, { records: recs });
      toast.success(`Attendance saved for ${r.data.saved} promoters`);
      fetchData();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setSubmitting(false); }
  };

  if (loading) return <Card><CardContent className="py-8 text-center text-muted-foreground">Loading promoters...</CardContent></Card>;
  if (!data?.promoters?.length) return null;

  const unmarked = data.promoters.filter(p => !p.marked).length;

  return (
    <Card data-testid="promoter-attendance-card">
      <CardHeader>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <UserCheck className="w-5 h-5 text-primary" />
            <CardTitle className="text-lg">Promoter Attendance</CardTitle>
          </div>
          <span className="text-sm text-muted-foreground">{data.marked}/{data.total} marked</span>
        </div>
        <CardDescription>Mark attendance for brand promoters at your store</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {data.promoters.map(p => {
          const rec = records[p.id] || {};
          const isAbsent = !rec.present && !rec.weekOff;
          return (
            <div key={p.id} className={`p-3 rounded-lg border ${rec.weekOff ? 'bg-gray-50 border-gray-200' : rec.present ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
              <div className="flex items-center justify-between mb-2">
                <div>
                  <span className="font-semibold">{p.name}</span>
                  <span className="text-xs text-muted-foreground ml-2">{p.brand}</span>
                  <span className={`ml-2 px-1.5 py-0.5 text-[10px] rounded-full ${p.category === 'Mobile' ? 'bg-blue-100 text-blue-700' : p.category === 'Finance' ? 'bg-purple-100 text-purple-700' : 'bg-green-100 text-green-700'}`}>{p.category}</span>
                </div>
                <div className="text-xs text-muted-foreground">Off: {p.weeklyOffDay}</div>
              </div>
              <div className="flex flex-wrap items-center gap-4">
                <div className="flex items-center gap-2">
                  <Label className="text-xs">Present</Label>
                  <Switch checked={rec.present && !rec.weekOff}
                    onCheckedChange={v => setRecords(prev => ({...prev, [p.id]: {...prev[p.id], present: v, weekOff: false}}))} />
                </div>
                <div className="flex items-center gap-2">
                  <Label className="text-xs">Week Off</Label>
                  <Switch checked={rec.weekOff}
                    onCheckedChange={v => setRecords(prev => ({...prev, [p.id]: {...prev[p.id], weekOff: v, present: false}}))} />
                </div>
                {rec.present && !rec.weekOff && (
                  <>
                    <div className="flex items-center gap-1">
                      <Clock className="w-3 h-3 text-muted-foreground" />
                      <Input type="time" className="w-28 h-7 text-xs" value={rec.timeIn || ''}
                        onChange={e => setRecords(prev => ({...prev, [p.id]: {...prev[p.id], timeIn: e.target.value}}))} />
                    </div>
                    <div>
                      {rec.photo ? (
                        <img src={rec.photo} alt="" className="h-8 rounded border" />
                      ) : (
                        <label className="cursor-pointer">
                          <input type="file" accept="image/*" capture="environment" className="hidden"
                            onChange={e => handlePhoto(p.id, e)} />
                          <Button variant="outline" size="sm" asChild><span><Camera className="w-3 h-3 mr-1" />Photo</span></Button>
                        </label>
                      )}
                    </div>
                  </>
                )}
                {isAbsent && (
                  <Input placeholder="Reason for absence" className="flex-1 h-7 text-xs" value={rec.reason || ''}
                    onChange={e => setRecords(prev => ({...prev, [p.id]: {...prev[p.id], reason: e.target.value}}))} />
                )}
              </div>
            </div>
          );
        })}
        <Button onClick={handleSubmit} disabled={submitting} className="w-full btn-primary" data-testid="save-attendance-btn">
          {submitting ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Saving...</> : <><Save className="w-4 h-4 mr-2" />Save Attendance</>}
        </Button>
      </CardContent>
    </Card>
  );
};

export default PromoterAttendance;
