import { useState } from 'react';
import axios from 'axios';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { Upload, ScanLine, Loader2, Check, X, FileDown, FileSpreadsheet } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const confidenceColor = (c) => c >= 95 ? 'bg-green-100 text-green-700 border-green-300'
  : c >= 80 ? 'bg-yellow-100 text-yellow-700 border-yellow-300'
  : 'bg-red-100 text-red-700 border-red-300';

const POScanner = () => {
  const qc = useQueryClient();
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState('');
  const [loading, setLoading] = useState(false);
  const [ocrText, setOcrText] = useState('');
  const [rows, setRows] = useState([]);   // {fullString, quantity, matches[], bestMatch, selectedItemNo, ocrText}
  const [poNumber, setPoNumber] = useState('');
  const [confirmedPoId, setConfirmedPoId] = useState(null);

  const onFileChange = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setFile(f);
    setPreview(URL.createObjectURL(f));
    setRows([]); setOcrText(''); setConfirmedPoId(null);
  };

  const handleScan = async () => {
    if (!file) { toast.error('Choose an image first'); return; }
    setLoading(true);
    try {
      const fd = new FormData(); fd.append('file', file);
      const { data } = await axios.post(`${API}/po/scan`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      setOcrText(data.ocrText);
      const hydrated = (data.items || []).map((r) => ({
        ...r,
        selectedItemNo: r.autoSelect && r.bestMatch ? r.bestMatch.itemNo : '',
        ocrText: r.fullString,
      }));
      setRows(hydrated);
      toast.success(`OCR complete — ${hydrated.length} lines parsed`);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Scan failed');
    } finally {
      setLoading(false);
    }
  };

  const updateRow = (i, patch) => {
    setRows((prev) => prev.map((r, idx) => idx === i ? { ...r, ...patch } : r));
  };

  const removeRow = (i) => setRows((prev) => prev.filter((_, idx) => idx !== i));

  const selectedRows = rows.filter((r) => r.selectedItemNo);

  const handleConfirm = async () => {
    if (selectedRows.length === 0) { toast.error('Select at least one match'); return; }
    try {
      const items = selectedRows.map((r) => {
        const m = (r.matches || []).find((x) => x.itemNo === r.selectedItemNo);
        return {
          ocrText: r.ocrText,
          itemNo: m?.itemNo || r.selectedItemNo,
          itemDescription: m?.itemDescription || '',
          manufacturerName: m?.manufacturerName || '',
          quantity: Number(r.quantity) || 0,
        };
      });
      const { data } = await axios.post(`${API}/po/confirm`, { poNumber: poNumber || undefined, items });
      toast.success(`PO ${data.poNumber} saved — ${data.itemCount} items`);
      setConfirmedPoId(data.id);
      qc.invalidateQueries({ queryKey: ['po', 'list'] });
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Save failed');
    }
  };

  const handleExport = async (fmt) => {
    if (!confirmedPoId) return;
    try {
      const r = await axios.get(`${API}/po/${confirmedPoId}/${fmt}`, { responseType: 'blob' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([r.data]));
      a.download = `po.${fmt === 'pdf' ? 'pdf' : 'xlsx'}`;
      a.click();
    } catch {
      toast.error('Download failed');
    }
  };

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <Card>
        <CardContent className="p-4 flex flex-wrap items-center gap-3">
          <label className="cursor-pointer">
            <input type="file" accept="image/*" className="hidden" onChange={onFileChange} data-testid="po-upload-input" />
            <Button variant="outline" asChild><span><Upload className="w-4 h-4 mr-2" />Upload PO Image</span></Button>
          </label>
          <Button onClick={handleScan} disabled={!file || loading} className="btn-primary" data-testid="po-scan-btn">
            {loading ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Scanning...</> : <><ScanLine className="w-4 h-4 mr-2" />Run OCR + Parse</>}
          </Button>
          <div className="flex-1" />
          <Input value={poNumber} onChange={(e) => setPoNumber(e.target.value)} placeholder="PO Number (optional)" className="w-48" data-testid="po-number-input" />
          <Button onClick={handleConfirm} disabled={selectedRows.length === 0} className="btn-primary" data-testid="po-confirm-btn">
            <Check className="w-4 h-4 mr-2" />Confirm ({selectedRows.length})
          </Button>
          {confirmedPoId && (
            <div className="flex gap-2">
              <Button variant="outline" size="sm" onClick={() => handleExport('pdf')} data-testid="po-export-pdf"><FileDown className="w-4 h-4 mr-1" />PDF</Button>
              <Button variant="outline" size="sm" onClick={() => handleExport('excel')} data-testid="po-export-excel"><FileSpreadsheet className="w-4 h-4 mr-1" />Excel</Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Split screen */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* LEFT — Image preview + parsed lines */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Parsed PO</CardTitle>
            <CardDescription>Base + variant combinations from your handwritten image</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {preview && (
              <img src={preview} alt="PO preview" className="w-full max-h-60 object-contain border rounded bg-gray-50" />
            )}
            {ocrText && (
              <details className="text-xs">
                <summary className="cursor-pointer text-muted-foreground">Raw OCR text ({ocrText.split('\n').length} lines)</summary>
                <pre className="bg-muted/30 rounded p-2 whitespace-pre-wrap mt-1">{ocrText}</pre>
              </details>
            )}
            {rows.length === 0 && !loading && (
              <div className="text-center py-10 text-sm text-muted-foreground">
                <ScanLine className="w-8 h-8 mx-auto opacity-40 mb-2" />
                Upload a PO image and run OCR to get started.
              </div>
            )}
            {rows.map((r, i) => (
              <div key={i} className={`border rounded-lg p-3 space-y-2 ${r.selectedItemNo ? 'bg-green-50 border-green-200' : 'bg-white'}`}
                data-testid={`po-row-${i}`}>
                <div className="flex justify-between items-start gap-2">
                  <div className="flex-1 min-w-0">
                    <div className="font-medium text-sm">{r.fullString}</div>
                    <div className="text-xs text-muted-foreground">
                      <Badge variant="outline" className="mr-1 text-[10px]">base: {r.base || '—'}</Badge>
                      {r.variant && <Badge variant="outline" className="text-[10px]">variant: {r.variant}</Badge>}
                    </div>
                  </div>
                  <Input type="number" value={r.quantity} onChange={(e) => updateRow(i, { quantity: e.target.value })}
                    className="w-20 h-8 text-right" data-testid={`po-qty-${i}`} />
                  <Button variant="ghost" size="sm" onClick={() => removeRow(i)} title="Remove">
                    <X className="w-3.5 h-3.5 text-red-500" />
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        {/* RIGHT — SAP matches per row */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">SAP Matches</CardTitle>
            <CardDescription>
              <span className="inline-block px-1.5 py-0.5 rounded border bg-green-50 text-green-700 text-[10px] mr-1">≥95 auto</span>
              <span className="inline-block px-1.5 py-0.5 rounded border bg-yellow-50 text-yellow-700 text-[10px] mr-1">80–94 suggest</span>
              <span className="inline-block px-1.5 py-0.5 rounded border bg-red-50 text-red-700 text-[10px]">&lt;80 manual</span>
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {rows.map((r, i) => (
              <div key={i} className="border rounded-lg p-3 space-y-1.5">
                <div className="text-xs text-muted-foreground mb-1 truncate">For: <span className="font-mono">{r.fullString}</span></div>
                {(r.matches || []).length === 0 ? (
                  <div className="text-xs text-red-600">No matches — upload SAP items master</div>
                ) : r.matches.map((m) => {
                  const sel = r.selectedItemNo === m.itemNo;
                  return (
                    <button key={m.itemNo} type="button"
                      onClick={() => updateRow(i, { selectedItemNo: sel ? '' : m.itemNo })}
                      className={`w-full text-left px-3 py-2 rounded border text-xs transition-all
                        ${sel ? 'bg-primary/10 border-primary shadow-sm' : 'hover:bg-muted/40 border-gray-200'}`}
                      data-testid={`po-match-${i}-${m.itemNo}`}>
                      <div className="flex justify-between items-start gap-2">
                        <div className="flex-1 min-w-0">
                          <div className="font-medium">{m.itemDescription}</div>
                          <div className="text-[10px] text-muted-foreground">
                            {m.itemNo} · {m.manufacturerName || '—'}
                            {m.reason === 'learned' && <span className="ml-1 text-blue-600">(learned)</span>}
                          </div>
                        </div>
                        <span className={`px-2 py-0.5 text-[10px] rounded border font-semibold whitespace-nowrap ${confidenceColor(m.confidence)}`}>
                          {m.confidence}%
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

export default POScanner;
