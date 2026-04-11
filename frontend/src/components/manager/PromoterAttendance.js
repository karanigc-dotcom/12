import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { toast } from 'sonner';
import { UserCheck, UserPlus, UserMinus, CheckCircle, XCircle, Clock, Loader2, Edit, Phone, CalendarDays, ShieldCheck } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

const getCategoryStyle = (category) => {
  if (category === 'Mobile') return 'bg-blue-100 text-blue-700';
  if (category === 'Finance') return 'bg-purple-100 text-purple-700';
  return 'bg-green-100 text-green-700';
};

const getPresenceIcon = (present) => {
  if (present === true) return <CheckCircle className="w-4 h-4 text-green-600" />;
  if (present === false) return <XCircle className="w-4 h-4 text-red-500" />;
  return <Clock className="w-4 h-4 text-gray-400" />;
};

const getPresenceStyle = (present) => {
  if (present === true) return 'bg-green-50 border-green-200';
  if (present === false) return 'bg-red-50 border-red-200';
  return 'bg-gray-50';
};

const PromoterAttendance = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [addOpen, setAddOpen] = useState(false);
  const [removeTarget, setRemoveTarget] = useState(null);
  const [removeReason, setRemoveReason] = useState('');
  const [editTarget, setEditTarget] = useState(null);
  const [editForm, setEditForm] = useState({ weeklyOffDay: '', mobile: '', brand: '' });
  const [submitting, setSubmitting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [addForm, setAddForm] = useState({ name: '', mobile: '', brand: '', category: 'Retail' });
  const [brands, setBrands] = useState([]);

  const fetchPromoters = useCallback(async () => {
    setLoading(true);
    try { const r = await axios.get(`${API}/manager/store-promoters`); setData(r.data); }
    catch (err) { toast.error('Failed to load promoters'); }
    finally { setLoading(false); }
  }, []);

  const fetchBrands = useCallback(async () => {
    try { const r = await axios.get(`${API}/brands`); setBrands(r.data); } catch (err) { toast.error('Failed to load brands'); }
  }, []);

  useEffect(() => { fetchPromoters(); fetchBrands(); }, [fetchPromoters, fetchBrands]);

  const handleAddRequest = async () => {
    if (!addForm.name || !addForm.brand) { toast.error('Name and Brand required'); return; }
    setSubmitting(true);
    try {
      await axios.post(`${API}/manager/promoter-request`, { ...addForm, action: 'add' });
      toast.success('Add request submitted for approval');
      setAddOpen(false); setAddForm({ name: '', mobile: '', brand: '', category: 'Retail' }); fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setSubmitting(false); }
  };

  const handleRemoveRequest = async () => {
    if (!removeTarget) return;
    setSubmitting(true);
    try {
      await axios.post(`${API}/manager/promoter-request`, { promoterId: removeTarget.id, action: 'remove', reason: removeReason, category: removeTarget.category });
      toast.success('Remove request submitted'); setRemoveTarget(null); setRemoveReason(''); fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setSubmitting(false); }
  };

  const handleEditSave = async () => {
    if (!editTarget) return;
    setSubmitting(true);
    try {
      await axios.put(`${API}/manager/promoter-update/${editTarget.id}`, {
        weeklyOffDay: editForm.weeklyOffDay || null,
        mobile: editForm.mobile || null,
        brand: editForm.brand || null,
      });
      toast.success('Updated');
      if (editForm.brand && editForm.brand !== editTarget.brand) {
        toast.info('Brand change sent for review');
      }
      setEditTarget(null); fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setSubmitting(false); }
  };

  const handleConfirmAttendance = async () => {
    setConfirming(true);
    try {
      await axios.post(`${API}/manager/confirm-attendance`);
      toast.success('Attendance confirmed!'); fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setConfirming(false); }
  };

  if (loading) return <Card><CardContent className="py-6 text-center text-muted-foreground">Loading...</CardContent></Card>;
  if (!data?.promoters?.length && !data?.pendingRequests?.length) return null;

  const present = data.promoters.filter(p => p.present === true);
  const isAfterNoon = new Date().getUTCHours() >= 7; // 12:30 IST = ~7 UTC
  const showConfirmButton = isAfterNoon && !data.attendanceConfirmed;

  return (
    <>
      <Card data-testid="promoter-attendance-card">
        <CardHeader>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <UserCheck className="w-5 h-5 text-primary" />
              <CardTitle className="text-lg">Store Promoters</CardTitle>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs text-green-600 font-medium">{present.length} present</span>
              <span className="text-xs text-muted-foreground">/ {data.promoters.length} total</span>
              <Dialog open={addOpen} onOpenChange={setAddOpen}>
                <DialogTrigger asChild><Button size="sm" variant="outline"><UserPlus className="w-3 h-3 mr-1" />Add</Button></DialogTrigger>
                <DialogContent>
                  <DialogHeader><DialogTitle>Request New Promoter</DialogTitle><DialogDescription>Submit for head approval</DialogDescription></DialogHeader>
                  <div className="space-y-3">
                    <div><Label>Name *</Label><Input value={addForm.name} onChange={e => setAddForm({...addForm, name: e.target.value})} /></div>
                    <div><Label>Mobile</Label><Input value={addForm.mobile} onChange={e => setAddForm({...addForm, mobile: e.target.value})} /></div>
                    <div><Label>Brand *</Label>
                      <Select value={addForm.brand} onValueChange={v => {
                        const b = brands.find(br => br.name === v);
                        setAddForm({...addForm, brand: v, category: b?.category || addForm.category});
                      }}>
                        <SelectTrigger><SelectValue placeholder="Select brand" /></SelectTrigger>
                        <SelectContent>{brands.map(b => <SelectItem key={b.id} value={b.name}>{b.name} ({b.category})</SelectItem>)}</SelectContent>
                      </Select></div>
                    <div><Label>Category</Label>
                      <Select value={addForm.category} onValueChange={v => setAddForm({...addForm, category: v})}>
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent><SelectItem value="Retail">Retail</SelectItem><SelectItem value="Mobile">Mobile</SelectItem><SelectItem value="Finance">Finance</SelectItem></SelectContent>
                      </Select></div>
                    <Button onClick={handleAddRequest} disabled={submitting} className="w-full btn-primary">{submitting ? 'Submitting...' : 'Submit Request'}</Button>
                  </div>
                </DialogContent>
              </Dialog>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-2">
          {data.promoters.map(p => (
            <div key={p.id} className={`flex items-center justify-between p-2 rounded-lg border text-sm ${getPresenceStyle(p.present)}`}>
              <div className="flex items-center gap-2 flex-1">
                {getPresenceIcon(p.present)}
                <div>
                  <span className="font-medium">{p.name}</span>
                  {p.email && <span className="text-[10px] text-blue-600 ml-1">({p.email})</span>}
                  <span className="text-xs text-muted-foreground ml-2">{p.brand}</span>
                  <span className={`ml-1 px-1 py-0 text-[9px] rounded ${getCategoryStyle(p.category)}`}>{p.category}</span>
                </div>
              </div>
              <div className="flex items-center gap-1">
                {p.attendance?.timeIn && <span className="text-xs text-muted-foreground">{p.attendance.timeIn}</span>}
                <span className="text-[10px] text-muted-foreground">{p.weeklyOffDay?.slice(0, 3)}</span>
                <Button variant="ghost" size="sm" className="h-6 px-1" onClick={() => { setEditTarget(p); setEditForm({ weeklyOffDay: p.weeklyOffDay || '', mobile: p.mobile || '', brand: p.brand || '' }); }} title="Edit"><Edit className="w-3 h-3 text-blue-500" /></Button>
                <Button variant="ghost" size="sm" className="h-6 px-1" onClick={() => setRemoveTarget(p)} title="Remove"><UserMinus className="w-3 h-3 text-red-500" /></Button>
              </div>
            </div>
          ))}

          {/* Confirm Attendance Button */}
          {showConfirmButton ? (
            <Button onClick={handleConfirmAttendance} disabled={confirming} className="w-full bg-green-600 hover:bg-green-700 mt-2" data-testid="confirm-attendance-btn">
              {confirming ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <ShieldCheck className="w-4 h-4 mr-2" />}
              Confirm Attendance is Accurate
            </Button>
          ) : data.attendanceConfirmed ? (
            <div className="text-center text-xs text-green-600 py-2 flex items-center justify-center gap-1">
              <CheckCircle className="w-3 h-3" /> Attendance confirmed at {data.confirmedAt ? new Date(data.confirmedAt).toLocaleTimeString() : 'today'}
            </div>
          ) : null}

          {data.pendingRequests?.length > 0 && (
            <div className="pt-2 border-t mt-2">
              <p className="text-xs text-muted-foreground mb-1">Pending Requests:</p>
              {data.pendingRequests.map(r => (
                <div key={r.id} className="text-xs p-1.5 bg-yellow-50 rounded mb-1">
                  <span className="font-medium">{r.action === 'add' ? '+ Add' : '- Remove'}: {r.name}</span>
                  <span className="text-yellow-600 ml-2">Awaiting approval</span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Edit Promoter Dialog */}
      <Dialog open={!!editTarget} onOpenChange={() => setEditTarget(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Update {editTarget?.name}</DialogTitle>
            <DialogDescription>Update weekly off day and mobile number</DialogDescription></DialogHeader>
          <div className="space-y-3">
            <div>
              <Label className="flex items-center gap-1"><Phone className="w-3 h-3" /> Mobile Number</Label>
              <Input value={editForm.mobile} onChange={e => setEditForm({...editForm, mobile: e.target.value})} placeholder="Enter mobile number" />
            </div>
            <div>
              <Label>Brand</Label>
              <Select value={editForm.brand} onValueChange={v => {
                const b = brands.find(br => br.name === v);
                setEditForm({...editForm, brand: v});
              }}>
                <SelectTrigger><SelectValue placeholder="Select brand" /></SelectTrigger>
                <SelectContent>{brands.map(b => <SelectItem key={b.id} value={b.name}>{b.name} ({b.category})</SelectItem>)}</SelectContent>
              </Select>
              {editTarget && editForm.brand && editForm.brand !== editTarget.brand && (
                <p className="text-xs text-yellow-600 mt-1">Brand change will be sent to retail head for review</p>
              )}
            </div>
            <div>
              <Label className="flex items-center gap-1"><CalendarDays className="w-3 h-3" /> Weekly Off Day</Label>
              <Select value={editForm.weeklyOffDay} onValueChange={v => setEditForm({...editForm, weeklyOffDay: v})}>
                <SelectTrigger><SelectValue placeholder="Select day" /></SelectTrigger>
                <SelectContent>{WEEKDAYS.map(d => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <Button onClick={handleEditSave} disabled={submitting} className="w-full btn-primary">{submitting ? 'Saving...' : 'Save Changes'}</Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Remove Confirmation */}
      <Dialog open={!!removeTarget} onOpenChange={() => setRemoveTarget(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Remove {removeTarget?.name}?</DialogTitle>
            <DialogDescription>Goes to head for approval</DialogDescription></DialogHeader>
          <div className="space-y-3">
            <div><Label>Reason</Label><Textarea value={removeReason} onChange={e => setRemoveReason(e.target.value)} placeholder="Reason..." /></div>
            <Button onClick={handleRemoveRequest} disabled={submitting} variant="destructive" className="w-full">{submitting ? 'Submitting...' : 'Submit Remove Request'}</Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
};

export default PromoterAttendance;
