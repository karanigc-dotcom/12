import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Slider } from '@/components/ui/slider';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { UserCheck, CheckCircle, Star, Loader2 } from 'lucide-react';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const getCategoryStyle = (category) => {
  if (category === 'Mobile') return 'bg-blue-100 text-blue-700';
  if (category === 'Finance') return 'bg-purple-100 text-purple-700';
  return 'bg-green-100 text-green-700';
};

const renderPromoterAction = (promoter, onVerify) => {
  if (promoter.verified) {
    return <span className="flex items-center gap-1 text-xs text-green-600"><CheckCircle className="w-3 h-3" />Verified ({promoter.verification.averageRating}/5)</span>;
  }
  if (promoter.attendance?.present) {
    return <Button size="sm" onClick={() => onVerify(promoter)}>Verify</Button>;
  }
  return <span className="text-xs text-red-500">{promoter.attendance?.weekOff ? 'Week Off' : 'Absent'}</span>;
};

const PromoterVerification = ({ storeId, onComplete }) => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [ratings, setRatings] = useState({ grooming: 3, uniform: 3, productKnowledge: 3, salesPush: 3, remarks: '' });

  const fetchPromoters = useCallback(async () => {
    setLoading(true);
    try { const r = await axios.get(`${API}/head/promoters-for-verification?store_id=${storeId}`); setData(r.data); }
    catch (err) { devLog('Failed to load promoters for verification:', err.message); }
    finally { setLoading(false); }
  }, [storeId]);

  useEffect(() => { if (storeId) fetchPromoters(); }, [storeId, fetchPromoters]);

  const handleVerify = async () => {
    if (!selected) return;
    setSubmitting(true);
    try {
      await axios.post(`${API}/head/verify-promoter`, {
        promoterId: selected.id, attendanceDate: data.date,
        grooming: ratings.grooming, uniform: ratings.uniform,
        productKnowledge: ratings.productKnowledge, salesPush: ratings.salesPush,
        remarks: ratings.remarks || null,
      });
      toast.success(`Verified ${selected.name}`);
      setSelected(null);
      setRatings({ grooming: 3, uniform: 3, productKnowledge: 3, salesPush: 3, remarks: '' });
      fetchPromoters();
    } catch (e) { toast.error(e.response?.data?.detail || 'Failed'); }
    finally { setSubmitting(false); }
  };

  if (loading) return <div className="text-center py-4 text-muted-foreground">Loading promoters...</div>;
  if (!data?.promoters?.length) return <p className="text-sm text-muted-foreground">No promoters to verify at this store</p>;

  const present = data.promoters.filter(p => p.attendance?.present);
  const verified = data.promoters.filter(p => p.verified);

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold flex items-center gap-2"><UserCheck className="w-4 h-4" />Promoter Verification</h3>
        <span className="text-xs text-muted-foreground">{verified.length}/{present.length} verified</span>
      </div>

      {data.promoters.map(p => {
        const isPresent = p.attendance?.present;
        return (
          <div key={p.id} className={`p-3 rounded-lg border text-sm ${p.verified ? 'bg-green-50 border-green-200' : isPresent ? 'bg-white' : 'bg-gray-50 border-gray-200'}`}>
            <div className="flex items-center justify-between">
              <div>
                <span className="font-medium">{p.name}</span>
                <span className="text-xs text-muted-foreground ml-2">{p.brand}</span>
                <span className={`ml-2 px-1.5 py-0.5 text-[10px] rounded-full ${getCategoryStyle(p.category)}`}>{p.category}</span>
              </div>
              {renderPromoterAction(p, setSelected)}
            </div>
          </div>
        );
      })}

      {/* Verification Dialog */}
      <Dialog open={!!selected} onOpenChange={() => setSelected(null)}>
        <DialogContent className="max-w-md max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>Verify: {selected?.name}</DialogTitle></DialogHeader>
          {selected && (
            <div className="space-y-4">
              <p className="text-sm text-muted-foreground">{selected.brand} — {selected.category}</p>
              {[
                { key: 'grooming', label: 'Grooming' },
                { key: 'uniform', label: 'Uniform' },
                { key: 'productKnowledge', label: 'Product Knowledge' },
                { key: 'salesPush', label: 'Sales Push' },
              ].map(({ key, label }) => (
                <div key={key} className="space-y-1">
                  <div className="flex justify-between"><Label className="text-sm">{label}</Label>
                    <span className="text-lg font-bold text-primary">{ratings[key]}</span></div>
                  <Slider value={[ratings[key]]} onValueChange={([v]) => setRatings(prev => ({...prev, [key]: v}))}
                    min={1} max={5} step={1} />
                </div>
              ))}
              <div><Label className="text-sm">Remarks (optional)</Label>
                <Textarea rows={2} value={ratings.remarks} onChange={e => setRatings(prev => ({...prev, remarks: e.target.value}))} placeholder="Any observations..." /></div>
              <Button onClick={handleVerify} disabled={submitting} className="w-full btn-primary">
                {submitting ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Star className="w-4 h-4 mr-2" />}Submit Verification
              </Button>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default PromoterVerification;
