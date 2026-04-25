import { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { toast } from 'sonner';
import { Upload, ScanLine, Loader2, Check, X, FileDown, FileSpreadsheet, Trash2, Zap, Edit, RefreshCw, ChevronDown, ChevronUp, ArrowDown, Image as ImageIcon } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const confidenceColor = (c) => c >= 95 ? 'bg-green-100 text-green-700 border-green-300'
  : c >= 80 ? 'bg-yellow-100 text-yellow-700 border-yellow-300'
  : 'bg-red-100 text-red-700 border-red-300';

// ─── Single scan job card ─────────────────────────────────────────────
const ScanJob = ({ job, onUpdate, onRemove, poFormat = 'auto' }) => {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [draftText, setDraftText] = useState('');
  const [collapsedRows, setCollapsedRows] = useState({});  // { [i]: true } for manually collapsed rows
  const [activeRow, setActiveRow] = useState(-1);  // currently focused row for keyboard shortcuts

  const updateRow = (i, patch) => {
    onUpdate({ rows: job.rows.map((r, idx) => idx === i ? { ...r, ...patch } : r) });
  };
  const removeRow = (i) => onUpdate({ rows: job.rows.filter((_, idx) => idx !== i) });

  const addManualRow = () => {
    const newRow = {
      base: '', variant: '',
      quantity: 1, qtyDefaulted: true,
      fullString: '', source: '__manual__',
      matches: [], selectedItemNo: '',
      ocrText: '', isManual: true,
    };
    onUpdate({ rows: [...job.rows, newRow] });
  };

  // Update row description; debounce live SKU lookup so we can suggest matches as the user types
  const updateManualText = (i, text) => {
    const updated = job.rows.map((r, idx) => idx === i
      ? { ...r, fullString: text, base: text, ocrText: text, selectedItemNo: '' }
      : r);
    onUpdate({ rows: updated });
    // Debounced lookup
    if (text.trim().length < 3) return;
    clearTimeout(window.__poManualLookup);
    window.__poManualLookup = setTimeout(async () => {
      try {
        const r = await axios.get(`${API}/po/match?q=${encodeURIComponent(text)}&po_format=${encodeURIComponent(poFormat)}`);
        const matches = r.data?.matches || [];
        // Update only this row's matches (re-fetch current rows in case of races)
        onUpdate({
          rows: job.rows.map((row, idx) => idx === i
            ? { ...row, fullString: text, base: text, ocrText: text, matches }
            : row),
        });
      } catch {/* silent */ }
    }, 350);
  };

  const selected = job.rows.filter((r) => r.selectedItemNo);
  const matchedCount = selected.length;
  const totalCount = job.rows.length;

  // Auto-collapse rows after selection; stays collapsed unless user manually expands
  const isCollapsed = (i) => {
    if (collapsedRows[i] === false) return false;  // user forced expand
    if (collapsedRows[i] === true) return true;     // user forced collapse
    return !!job.rows[i]?.selectedItemNo;           // auto-collapse when selected
  };
  const toggleCollapse = (i) => setCollapsedRows((prev) => ({ ...prev, [i]: !isCollapsed(i) }));

  const nextUnmatchedIndex = () => job.rows.findIndex((r) => !r.selectedItemNo);
  const jumpToNextUnmatched = () => {
    const idx = nextUnmatchedIndex();
    if (idx === -1) { toast.success('All rows matched!'); return; }
    setCollapsedRows((prev) => ({ ...prev, [idx]: false }));
    setActiveRow(idx);
    // Scroll into view
    setTimeout(() => {
      document.querySelector(`[data-row-anchor="${job.id}-${idx}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 50);
  };

  // Keyboard shortcuts for the active scan job
  useEffect(() => {
    if (job.confirmedPoId || job.rows.length === 0) return;
    const handler = (e) => {
      // Skip when typing in inputs / textareas
      const tag = (e.target?.tagName || '').toLowerCase();
      if (['input', 'textarea', 'select'].includes(tag)) return;

      if (e.key === 'n' || e.key === 'N') {
        e.preventDefault(); jumpToNextUnmatched(); return;
      }
      if (e.key === 'j' || e.key === 'ArrowDown') {
        e.preventDefault();
        setActiveRow((prev) => Math.min((prev < 0 ? -1 : prev) + 1, job.rows.length - 1));
        return;
      }
      if (e.key === 'k' || e.key === 'ArrowUp') {
        e.preventDefault();
        setActiveRow((prev) => Math.max((prev < 0 ? 0 : prev) - 1, 0));
        return;
      }
      // 1-5: pick Nth match of active row
      if (/^[1-5]$/.test(e.key) && activeRow >= 0) {
        e.preventDefault();
        const row = job.rows[activeRow];
        const n = parseInt(e.key, 10) - 1;
        const m = row?.matches?.[n];
        if (m) updateRow(activeRow, { selectedItemNo: m.itemNo });
        return;
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job.rows, job.confirmedPoId, activeRow]);

  // Scroll active row into view
  useEffect(() => {
    if (activeRow < 0) return;
    document.querySelector(`[data-row-anchor="${job.id}-${activeRow}"]`)?.scrollIntoView({
      behavior: 'smooth', block: 'center',
    });
  }, [activeRow, job.id]);

  const handleEditStart = () => { setDraftText(job.ocrText); setEditing(true); };
  const handleReparse = async () => {
    try {
      onUpdate({ scanning: true });
      const { data } = await axios.post(`${API}/po/reparse`, { ocrText: draftText, poFormat });
      const hydrated = (data.items || []).map((r) => ({
        ...r,
        selectedItemNo: r.autoSelect && r.bestMatch ? r.bestMatch.itemNo : '',
        ocrText: r.fullString,
      }));
      onUpdate({ ocrText: data.ocrText, rows: hydrated, scanning: false });
      setEditing(false);
      toast.success(`Re-parsed — ${hydrated.length} lines`);
    } catch (e) {
      onUpdate({ scanning: false });
      toast.error(e.response?.data?.detail || 'Re-parse failed');
    }
  };

  const handleConfirm = async () => {
    if (selected.length === 0) { toast.error('Select at least one match'); return; }
    try {
      const items = selected.map((r) => {
        if (r.selectedItemNo === '__pending__') {
          return {
            ocrText: r.ocrText || r.fullString,
            itemNo: '',  // pending SKU — backend flags as pendingSku: true
            itemDescription: r.fullString,
            manufacturerName: '',
            quantity: Number(r.quantity) || 0,
          };
        }
        const m = (r.matches || []).find((x) => x.itemNo === r.selectedItemNo);
        return {
          ocrText: r.ocrText,
          itemNo: m?.itemNo || r.selectedItemNo,
          itemDescription: m?.itemDescription || '',
          manufacturerName: m?.manufacturerName || '',
          quantity: Number(r.quantity) || 0,
        };
      });
      const { data } = await axios.post(`${API}/po/confirm`,
        { poNumber: job.poNumber || undefined, items });
      toast.success(`PO ${data.poNumber} saved — ${data.itemCount} items`);
      onUpdate({ confirmedPoId: data.id, poNumber: data.poNumber });
      qc.invalidateQueries({ queryKey: ['po', 'list'] });
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Save failed');
    }
  };

  const handleExport = async (fmt) => {
    try {
      const r = await axios.get(`${API}/po/${job.confirmedPoId}/${fmt}`, { responseType: 'blob' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([r.data]));
      a.download = `${job.poNumber || 'po'}.${fmt === 'pdf' ? 'pdf' : 'xlsx'}`; a.click();
    } catch { toast.error('Download failed'); }
  };

  const statusBadge = () => {
    if (job.confirmedPoId) return <Badge className="bg-green-100 text-green-700 border-green-300">Saved · {job.poNumber}</Badge>;
    if (job.scanning) return <Badge className="bg-blue-50 text-blue-700 border-blue-200"><Loader2 className="w-3 h-3 mr-1 animate-spin inline" />Scanning</Badge>;
    if (job.error) return <Badge className="bg-red-100 text-red-700 border-red-300">Error</Badge>;
    if (job.rows.length > 0) return <Badge className="bg-yellow-50 text-yellow-700 border-yellow-300">Ready ({job.rows.length} lines)</Badge>;
    return <Badge variant="outline">Pending</Badge>;
  };

  return (
    <Card data-testid={`scan-job-${job.id}`}>
      <CardHeader className="pb-2 flex flex-row items-center justify-between space-y-0">
        <div>
          <CardTitle className="text-base truncate">{job.fileName}</CardTitle>
          <CardDescription>{statusBadge()}</CardDescription>
        </div>
        <div className="flex items-center gap-2">
          <Input value={job.poNumber} onChange={(e) => onUpdate({ poNumber: e.target.value })}
            placeholder="PO Number (optional)" className="w-44 h-8 text-xs" disabled={!!job.confirmedPoId}
            data-testid={`po-num-${job.id}`} />
          {!job.confirmedPoId && (
            <Button size="sm" className="btn-primary" onClick={handleConfirm} disabled={selected.length === 0}
              data-testid={`confirm-${job.id}`}>
              <Check className="w-4 h-4 mr-1" />Confirm ({selected.length})
            </Button>
          )}
          {job.confirmedPoId && (
            <>
              <Button variant="outline" size="sm" onClick={() => handleExport('pdf')}><FileDown className="w-4 h-4 mr-1" />PDF</Button>
              <Button variant="outline" size="sm" onClick={() => handleExport('excel')}><FileSpreadsheet className="w-4 h-4 mr-1" />Excel</Button>
            </>
          )}
          <Button variant="ghost" size="sm" onClick={onRemove} title="Remove job">
            <Trash2 className="w-4 h-4 text-red-500" />
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        {job.error && <div className="text-sm text-red-600 mb-2">{job.error}</div>}

        {/* Progress strip */}
        {job.rows.length > 0 && !job.confirmedPoId && (
          <div className="sticky top-0 z-10 mb-3 flex items-center gap-3 p-2 bg-white border rounded shadow-sm">
            <div className="flex-1">
              <div className="flex justify-between items-center text-xs mb-1">
                <span className="font-medium">{matchedCount}/{totalCount} matched</span>
                <span className="text-muted-foreground">{totalCount - matchedCount} remaining</span>
              </div>
              <div className="w-full h-1.5 bg-gray-200 rounded-full overflow-hidden">
                <div className="h-full bg-green-500 transition-all duration-300"
                  style={{ width: totalCount ? `${(matchedCount / totalCount) * 100}%` : 0 }} />
              </div>
            </div>
            {nextUnmatchedIndex() !== -1 && (
              <Button size="sm" variant="outline" onClick={jumpToNextUnmatched}
                className="text-xs" data-testid={`jump-next-${job.id}`}
                title="Keyboard: N">
                <ArrowDown className="w-3.5 h-3.5 mr-1" />Next unmatched
              </Button>
            )}
            <div className="hidden md:block text-[10px] text-muted-foreground leading-tight" title="Keyboard shortcuts">
              <kbd className="bg-muted rounded px-1">↑↓</kbd> row · <kbd className="bg-muted rounded px-1">1-5</kbd> pick · <kbd className="bg-muted rounded px-1">N</kbd> next
            </div>
          </div>
        )}

        {/* Top image + OCR block */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-3">
          {job.preview && <img src={job.preview} alt="PO" className="w-full max-h-56 object-contain border rounded bg-gray-50" />}
          <div>
            {job.ocrText && !editing && (
              <div className="text-xs border rounded bg-muted/20 p-2 space-y-1.5 h-full">
                <div className="flex justify-between items-center">
                  <span className="text-muted-foreground font-medium">Raw OCR ({job.ocrText.split('\n').length} lines)</span>
                  {!job.confirmedPoId && (
                    <Button size="sm" variant="ghost" className="h-6 px-2 text-xs" onClick={handleEditStart}
                      data-testid={`edit-ocr-${job.id}`}>
                      <Edit className="w-3 h-3 mr-1" />Fix & re-parse
                    </Button>
                  )}
                </div>
                <pre className="whitespace-pre-wrap max-h-48 overflow-auto">{job.ocrText}</pre>
              </div>
            )}
            {editing && (
              <div className="text-xs border rounded p-2 space-y-2 bg-blue-50 border-blue-200">
                <div className="text-blue-900 font-medium">Edit the OCR text below — fix misreads, keep <code className="bg-blue-100 px-1 rounded">"</code> for ditto marks, then re-parse.</div>
                <Textarea value={draftText} onChange={(e) => setDraftText(e.target.value)}
                  className="font-mono text-xs min-h-48" data-testid={`edit-ocr-textarea-${job.id}`} />
                <div className="flex gap-2 justify-end">
                  <Button size="sm" variant="outline" onClick={() => setEditing(false)}>Cancel</Button>
                  <Button size="sm" className="btn-primary" onClick={handleReparse}
                    disabled={job.scanning} data-testid={`reparse-btn-${job.id}`}>
                    {job.scanning ? <Loader2 className="w-3 h-3 mr-1 animate-spin" /> : <RefreshCw className="w-3 h-3 mr-1" />}
                    Re-parse
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Per-row: PO item | matches side-by-side so L/R always stay aligned */}
        <div className="space-y-2">
          {job.rows.map((r, i) => {
            const collapsed = isCollapsed(i);
            const chosen = r.matches?.find((m) => m.itemNo === r.selectedItemNo);
            return (
              <div key={i} data-row-anchor={`${job.id}-${i}`}
                className={`grid grid-cols-1 lg:grid-cols-2 gap-3 border rounded-lg p-2
                  ${r.selectedItemNo ? 'bg-green-50 border-green-300'
                    : (r.qtyDefaulted && Number(r.quantity) === 1 ? 'bg-yellow-50 border-yellow-300'
                    : 'bg-white border-gray-200')}
                  ${activeRow === i ? 'ring-2 ring-primary/60' : ''}`}>
                {/* LEFT — parsed PO line */}
                <div className="flex items-start gap-2">
                  <button type="button" onClick={() => setActiveRow(i)}
                    className={`text-[10px] font-mono rounded px-1.5 py-0.5 mt-0.5 transition-colors
                      ${activeRow === i ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-primary/20'}`}
                    title="Click or press ↑↓ to focus, then 1-5 to pick a match">
                    #{i + 1}
                  </button>
                  <div className="flex-1 min-w-0">
                    {r.isManual ? (
                      <Input value={r.fullString || ''}
                        onChange={(e) => updateManualText(i, e.target.value)}
                        placeholder="Type model description (e.g. Ace 7.0 Sup Soak Grey) or new SKU code..."
                        className="h-8 text-sm" disabled={!!job.confirmedPoId}
                        data-testid={`manual-text-${job.id}-${i}`} />
                    ) : (
                      <>
                        <div className="font-medium text-sm truncate">{r.fullString}</div>
                        {!collapsed && (
                          <div className="text-xs text-muted-foreground mt-0.5">
                            <Badge variant="outline" className="mr-1 text-[10px]">base: {r.base || '—'}</Badge>
                            {r.variant && <Badge variant="outline" className="text-[10px]">variant: {r.variant}</Badge>}
                          </div>
                        )}
                      </>
                    )}
                    {r.qtyDefaulted && Number(r.quantity) === 1 && !r.isManual && (
                      <div className="text-[10px] text-yellow-700 mt-0.5">Qty defaulted — verify before confirm</div>
                    )}
                  </div>
                  <Input type="number" value={r.quantity} onChange={(e) => updateRow(i, { quantity: e.target.value })}
                    className="w-16 h-8 text-right text-sm" disabled={!!job.confirmedPoId}
                    data-testid={`qty-${job.id}-${i}`} />
                  {!job.confirmedPoId && (
                    <Button variant="ghost" size="sm" onClick={() => removeRow(i)} className="h-8 w-8 p-0" title="Remove row">
                      <X className="w-3.5 h-3.5 text-red-500" />
                    </Button>
                  )}
                </div>

                {/* RIGHT — matches (collapsed = just the chosen) */}
                <div className="space-y-1.5">
                  {collapsed && (chosen || r.selectedItemNo === '__pending__') ? (
                    <button type="button" onClick={() => toggleCollapse(i)}
                      className={`w-full text-left px-3 py-2 rounded border text-xs flex justify-between items-center gap-2
                        ${r.selectedItemNo === '__pending__' ? 'bg-yellow-50 border-yellow-300' : 'bg-primary/10 border-primary'}`}
                      data-testid={`collapsed-match-${job.id}-${i}`}>
                      {r.selectedItemNo === '__pending__' ? (
                        <div className="flex-1 min-w-0">
                          <div className="font-medium truncate">{r.fullString}</div>
                          <div className="text-[10px] text-yellow-700">PENDING SKU · No SAP code yet</div>
                        </div>
                      ) : (
                        <>
                          <div className="flex-1 min-w-0">
                            <div className="font-medium truncate">{chosen.itemDescription}</div>
                            <div className="text-[10px] text-muted-foreground">{chosen.itemNo} · {chosen.manufacturerName || '—'}</div>
                          </div>
                          <span className={`px-2 py-0.5 text-[10px] rounded border font-semibold whitespace-nowrap ${confidenceColor(chosen.confidence)}`}>
                            {chosen.confidence}%
                          </span>
                        </>
                      )}
                      <ChevronDown className="w-3.5 h-3.5 text-muted-foreground" />
                    </button>
                  ) : (
                    <>
                      {(r.matches || []).length === 0 ? (
                        r.isManual ? (
                          <div className="text-xs px-3 py-2 space-y-1.5">
                            <div className="text-yellow-700">No SAP match — type at least 3 chars, or save as <b>Pending SKU</b> below.</div>
                            {(r.fullString || '').trim().length > 0 && !job.confirmedPoId && (
                              <Button size="sm" variant="outline" className="h-7 text-xs border-yellow-400 text-yellow-700 hover:bg-yellow-50"
                                onClick={() => updateRow(i, { selectedItemNo: '__pending__' })}
                                data-testid={`mark-pending-${job.id}-${i}`}>
                                Mark as Pending SKU
                              </Button>
                            )}
                          </div>
                        ) : (
                          <div className="text-xs text-red-600 px-3 py-2">No matches — upload SAP items master</div>
                        )
                      ) : (
                        <>
                          {r.selectedItemNo && (
                            <div className="flex justify-end">
                              <Button size="sm" variant="ghost" className="h-6 px-2 text-xs text-muted-foreground"
                                onClick={() => toggleCollapse(i)}>
                                <ChevronUp className="w-3 h-3 mr-1" />Hide
                              </Button>
                            </div>
                          )}
                          {r.matches.map((m) => {
                            const sel = r.selectedItemNo === m.itemNo;
                            return (
                              <button key={m.itemNo} type="button"
                                onClick={() => !job.confirmedPoId && updateRow(i, { selectedItemNo: sel ? '' : m.itemNo })}
                                disabled={!!job.confirmedPoId}
                                className={`w-full text-left px-3 py-2 rounded border text-xs transition-all
                                  ${sel ? 'bg-primary/10 border-primary shadow-sm' : 'hover:bg-muted/40 border-gray-200'}
                                  ${job.confirmedPoId ? 'opacity-60 cursor-not-allowed' : ''}`}
                                data-testid={`match-${job.id}-${i}-${m.itemNo}`}>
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
                        </>
                      )}
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {/* Manual entry button (always visible until confirmed) */}
        {!job.confirmedPoId && (
          <div className="mt-3">
            <Button size="sm" variant="outline" onClick={addManualRow}
              className="border-dashed text-xs"
              data-testid={`add-manual-${job.id}`}>
              + Add Row Manually (new model / not in SAP)
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
};

// ─── Main scanner ─────────────────────────────────────────────────────
const POScanner = () => {
  const qc = useQueryClient();
  const [jobs, setJobs] = useState([]);  // {id, file, fileName, preview, ocrText, rows, poNumber, scanning, error, confirmedPoId}
  const [batchRunning, setBatchRunning] = useState(false);
  const [progress, setProgress] = useState({ done: 0, total: 0 });
  const [bulkConfirming, setBulkConfirming] = useState(false);
  const [model, setModel] = useState('gemini-2.5-pro');
  const [poFormat, setPoFormat] = useState('auto');

  const { data: modelData } = useQuery({
    queryKey: ['po', 'models'],
    queryFn: async () => (await axios.get(`${API}/po/models`)).data,
    staleTime: 5 * 60_000,
  });
  const availableModels = modelData?.models || ['gpt-4o', 'gemini-2.5-pro', 'claude-sonnet-4.5'];

  const addFiles = useCallback((fileList) => {
    const added = Array.from(fileList).map((f, idx) => ({
      id: `${Date.now()}-${idx}-${Math.random().toString(36).slice(2, 8)}`,
      file: f,
      fileName: f.name || `pasted-${new Date().toISOString().replace(/[:.]/g, '-')}.png`,
      preview: URL.createObjectURL(f),
      ocrText: '', rows: [], poNumber: '',
      scanning: false, error: '', confirmedPoId: null,
    }));
    setJobs((prev) => [...prev, ...added]);
    return added.length;
  }, []);

  // ─── Global clipboard paste — copy image from WhatsApp/anywhere, paste here ───
  useEffect(() => {
    const handlePaste = (e) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      const imageFiles = [];
      for (const item of items) {
        if (item.type?.startsWith('image/')) {
          const blob = item.getAsFile();
          if (blob) {
            const ext = (blob.type.split('/')[1] || 'png').split(';')[0];
            const file = new File([blob], `pasted-${Date.now()}.${ext}`, { type: blob.type });
            imageFiles.push(file);
          }
        }
      }
      if (imageFiles.length > 0) {
        e.preventDefault();
        const count = addFiles(imageFiles);
        toast.success(`Pasted ${count} image${count > 1 ? 's' : ''}`);
      }
    };
    window.addEventListener('paste', handlePaste);
    return () => window.removeEventListener('paste', handlePaste);
  }, [addFiles]);

  // ─── Global drag-and-drop ───
  const onDrop = useCallback((e) => {
    e.preventDefault();
    const files = Array.from(e.dataTransfer?.files || []).filter((f) => f.type?.startsWith('image/'));
    if (files.length > 0) {
      const count = addFiles(files);
      toast.success(`Added ${count} image${count > 1 ? 's' : ''}`);
    }
  }, [addFiles]);
  const onDragOver = (e) => { e.preventDefault(); };

  const updateJob = (id, patch) => setJobs((prev) => prev.map((j) => j.id === id ? { ...j, ...patch } : j));
  const removeJob = (id) => setJobs((prev) => prev.filter((j) => j.id !== id));

  const scanJob = async (job) => {
    updateJob(job.id, { scanning: true, error: '' });
    try {
      const fd = new FormData(); fd.append('file', job.file);
      const { data } = await axios.post(`${API}/po/scan?model=${encodeURIComponent(model)}&po_format=${encodeURIComponent(poFormat)}`, fd,
        { headers: { 'Content-Type': 'multipart/form-data' } });
      const hydrated = (data.items || []).map((r) => ({
        ...r,
        selectedItemNo: r.autoSelect && r.bestMatch ? r.bestMatch.itemNo : '',
        ocrText: r.fullString,
      }));
      updateJob(job.id, { ocrText: data.ocrText, rows: hydrated, scanning: false });
    } catch (e) {
      updateJob(job.id, { scanning: false, error: e.response?.data?.detail || 'Scan failed' });
    } finally {
      setProgress((p) => ({ ...p, done: p.done + 1 }));
    }
  };

  const scanAll = async () => {
    const pending = jobs.filter((j) => !j.confirmedPoId && j.rows.length === 0 && !j.scanning);
    if (pending.length === 0) { toast.info('Nothing to scan'); return; }
    setBatchRunning(true);
    setProgress({ done: 0, total: pending.length });
    try {
      await Promise.all(pending.map((j) => scanJob(j)));
      toast.success(`Scanned ${pending.length} image${pending.length > 1 ? 's' : ''}`);
    } finally {
      setBatchRunning(false);
    }
  };

  const quickApproveAll = async () => {
    // Pre-select every row whose best match is ≥95% across ALL scanned-but-not-confirmed jobs
    const scannable = jobs.filter((j) => !j.confirmedPoId && j.rows.length > 0);
    if (scannable.length === 0) { toast.info('Run OCR first'); return; }

    const nextJobs = jobs.map((j) => {
      if (j.confirmedPoId || j.rows.length === 0) return j;
      return {
        ...j,
        rows: j.rows.map((r) => {
          if (r.selectedItemNo) return r;
          const best = (r.matches && r.matches[0]) || null;
          if (best && best.confidence >= 95) return { ...r, selectedItemNo: best.itemNo };
          return r;
        }),
      };
    });
    setJobs(nextJobs);

    // Auto-confirm each job that now has at least one selected match
    const toConfirm = nextJobs.filter((j) => !j.confirmedPoId && j.rows.some((r) => r.selectedItemNo));
    if (toConfirm.length === 0) { toast.warning('No ≥95% matches to approve'); return; }

    setBulkConfirming(true);
    let ok = 0, skipped = 0;
    for (const job of toConfirm) {
      const selected = job.rows.filter((r) => r.selectedItemNo);
      if (selected.length === 0) { skipped++; continue; }
      try {
        const items = selected.map((r) => {
          const m = (r.matches || []).find((x) => x.itemNo === r.selectedItemNo);
          return {
            ocrText: r.ocrText,
            itemNo: m?.itemNo || r.selectedItemNo,
            itemDescription: m?.itemDescription || '',
            manufacturerName: m?.manufacturerName || '',
            quantity: Number(r.quantity) || 0,
          };
        });
        const { data } = await axios.post(`${API}/po/confirm`,
          { poNumber: job.poNumber || undefined, items });
        setJobs((prev) => prev.map((x) => x.id === job.id
          ? { ...x, confirmedPoId: data.id, poNumber: data.poNumber }
          : x));
        ok++;
      } catch (e) {
        skipped++;
      }
    }
    setBulkConfirming(false);
    qc.invalidateQueries({ queryKey: ['po', 'list'] });
    toast.success(`Auto-approved ${ok} PO${ok !== 1 ? 's' : ''}${skipped > 0 ? ` · ${skipped} skipped` : ''}`);
  };

  const pendingCount = jobs.filter((j) => !j.confirmedPoId && j.rows.length === 0 && !j.scanning).length;
  const totalSelected = jobs.reduce((sum, j) => sum + j.rows.filter((r) => r.selectedItemNo).length, 0);
  const autoApprovable = jobs.reduce((sum, j) => {
    if (j.confirmedPoId) return sum;
    return sum + j.rows.filter((r) => !r.selectedItemNo && r.matches?.[0]?.confidence >= 95).length;
  }, 0);

  return (
    <div className="space-y-4" onDrop={onDrop} onDragOver={onDragOver}>
      {/* Paste & keyboard hint */}
      <div className="rounded-lg border border-dashed border-primary/40 bg-primary/5 px-3 py-2 flex items-center gap-2 text-xs text-primary" data-testid="po-paste-hint">
        <ImageIcon className="w-4 h-4 shrink-0" />
        <span className="flex-1">
          <b>Tip</b>: Copy a PO image from WhatsApp and press <kbd className="bg-white border rounded px-1 mx-0.5">Ctrl</kbd>+<kbd className="bg-white border rounded px-1 mx-0.5">V</kbd> (or ⌘V on Mac) to paste it here.
          You can also drag-drop images or use the Add Image(s) button.
        </span>
      </div>

      {/* Toolbar */}
      <Card>
        <CardContent className="p-4 flex flex-wrap items-center gap-3">
          <label className="cursor-pointer">
            <input type="file" accept="image/*" multiple className="hidden"
              onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ''; }}
              data-testid="po-upload-input" />
            <Button variant="outline" asChild><span><Upload className="w-4 h-4 mr-2" />Add Image(s)</span></Button>
          </label>
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-muted-foreground">Model:</span>
            <Select value={model} onValueChange={setModel}>
              <SelectTrigger className="w-40 h-9" data-testid="po-model-select"><SelectValue /></SelectTrigger>
              <SelectContent>
                {availableModels.map((m) => (
                  <SelectItem key={m} value={m}>{m}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-muted-foreground">Format:</span>
            <Select value={poFormat} onValueChange={setPoFormat}>
              <SelectTrigger className="w-36 h-9" data-testid="po-format-select"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="auto">Auto-detect</SelectItem>
                <SelectItem value="tabular">Tabular (Model|Qty)</SelectItem>
                <SelectItem value="base_variant">Base + Variants</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button onClick={scanAll} disabled={pendingCount === 0 || batchRunning} className="btn-primary"
            data-testid="po-scan-all-btn">
            {batchRunning
              ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Scanning {progress.done}/{progress.total}...</>
              : <><ScanLine className="w-4 h-4 mr-2" />Run OCR {pendingCount > 0 ? `on ${pendingCount}` : 'All'}</>
            }
          </Button>
          <Button onClick={quickApproveAll} disabled={autoApprovable === 0 || bulkConfirming}
            className="bg-green-600 hover:bg-green-700 text-white" data-testid="po-quick-approve-btn">
            {bulkConfirming
              ? <><Loader2 className="w-4 h-4 mr-2 animate-spin" />Confirming...</>
              : <><Zap className="w-4 h-4 mr-2" />Quick-approve ≥95%{autoApprovable > 0 ? ` (${autoApprovable})` : ''}</>
            }
          </Button>
          <div className="flex-1" />
          <div className="text-sm text-muted-foreground">
            <span className="font-medium">{jobs.length}</span> image{jobs.length !== 1 ? 's' : ''} · <span className="font-medium">{totalSelected}</span> matches selected
          </div>
        </CardContent>
        {/* Live progress bar */}
        {batchRunning && progress.total > 0 && (
          <div className="px-4 pb-3" data-testid="po-progress">
            <div className="w-full h-2 bg-gray-200 rounded-full overflow-hidden">
              <div className="h-full bg-primary transition-all duration-300"
                style={{ width: `${(progress.done / progress.total) * 100}%` }} />
            </div>
            <div className="text-xs text-muted-foreground mt-1">
              Processed {progress.done} of {progress.total} images
            </div>
          </div>
        )}
      </Card>

      {/* Legend */}
      {jobs.length === 0 && (
        <Card className="border-dashed border-2">
          <CardContent className="py-12 text-center">
            <ImageIcon className="w-12 h-12 mx-auto opacity-30 mb-3" />
            <p className="text-sm font-medium mb-1">Drop images here, paste from clipboard (Ctrl+V), or click Add Image(s)</p>
            <p className="text-xs text-muted-foreground">Each image becomes its own PO — you can add multiple at once.</p>
          </CardContent>
        </Card>
      )}

      {/* Stacked scan jobs */}
      {jobs.map((job) => (
        <ScanJob key={job.id} job={job} poFormat={poFormat}
          onUpdate={(patch) => updateJob(job.id, patch)}
          onRemove={() => removeJob(job.id)} />
      ))}
    </div>
  );
};

export default POScanner;
