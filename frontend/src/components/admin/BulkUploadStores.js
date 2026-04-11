import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { toast } from 'sonner';
import { Upload, Download, CheckCircle, XCircle, FileSpreadsheet, RefreshCw } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const BulkUploadStores = ({ onUploadComplete }) => {
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [results, setResults] = useState(null);
  const [mode, setMode] = useState('create'); // 'create' or 'update'

  const handleDownloadTemplate = async () => {
    try {
      const response = await axios.get(`${API}/admin/download-template/stores`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'stores_template.xlsx');
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success('Template downloaded');
    } catch (err) { toast.error('Failed to download template'); }
  };

  const handleDownloadCurrent = async () => {
    try {
      const response = await axios.get(`${API}/admin/export-stores-full`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `stores_current_data.xlsx`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success('Current store data downloaded — fill missing fields and re-upload');
    } catch (err) { toast.error('Failed to download'); }
  };

  const handleFileChange = (e) => {
    const f = e.target.files[0];
    if (f) {
      if (!f.name.endsWith('.xlsx') && !f.name.endsWith('.xls')) {
        toast.error('Please select an Excel file');
        return;
      }
      setFile(f);
      setResults(null);
    }
  };

  const handleUpload = async () => {
    if (!file) { toast.error('Please select a file'); return; }
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    const endpoint = mode === 'update' ? 'bulk-update-stores' : 'bulk-upload-stores';
    try {
      const response = await axios.post(`${API}/admin/${endpoint}`, formData, { headers: { 'Content-Type': 'multipart/form-data' } });
      setResults(response.data);
      if (response.data.success.length > 0) {
        toast.success(`${response.data.success.length} stores ${mode === 'update' ? 'updated' : 'created'}`);
        onUploadComplete?.();
      }
      if (response.data.errors.length > 0) toast.error(`${response.data.errors.length} errors`);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed');
    } finally { setUploading(false); }
  };

  const handleClose = () => { setOpen(false); setFile(null); setResults(null); setMode('create'); };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" data-testid="bulk-upload-stores-button">
          <Upload className="w-4 h-4 mr-2" />Bulk Upload
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="bulk-upload-stores-dialog">
        <DialogHeader>
          <DialogTitle>Bulk Store Management</DialogTitle>
          <DialogDescription>Create new stores or update existing ones with head/manager assignments</DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* Mode toggle */}
          <div className="flex border rounded-md overflow-hidden">
            <button onClick={() => { setMode('create'); setResults(null); }}
              className={`flex-1 px-4 py-2 text-sm font-medium transition-colors ${mode === 'create' ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'}`}
              data-testid="mode-create">
              Create New Stores
            </button>
            <button onClick={() => { setMode('update'); setResults(null); }}
              className={`flex-1 px-4 py-2 text-sm font-medium transition-colors ${mode === 'update' ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'}`}
              data-testid="mode-update">
              Update Existing Stores
            </button>
          </div>

          {/* Step 1: Download */}
          <div className="border rounded-lg p-4 bg-secondary">
            <div className="flex items-start justify-between gap-3">
              <div className="flex-1">
                <h4 className="font-semibold text-sm mb-1">
                  {mode === 'create' ? 'Step 1: Download Blank Template' : 'Step 1: Download Current Store Data'}
                </h4>
                <p className="text-xs text-muted-foreground">
                  {mode === 'create'
                    ? 'Get the template with all columns — fill in store details and head/manager emails'
                    : 'Download all stores with current assignments. Empty green cells can be filled with new email addresses.'}
                </p>
              </div>
              {mode === 'create' ? (
                <Button onClick={handleDownloadTemplate} size="sm" variant="outline" data-testid="download-template-button">
                  <Download className="w-4 h-4 mr-2" />Template
                </Button>
              ) : (
                <Button onClick={handleDownloadCurrent} size="sm" variant="outline" data-testid="download-current-button">
                  <Download className="w-4 h-4 mr-2" />Current Data
                </Button>
              )}
            </div>
          </div>

          {/* Step 2: Upload */}
          <div className="border rounded-lg p-4">
            <h4 className="font-semibold text-sm mb-3">Step 2: Upload Filled File</h4>
            <input type="file" accept=".xlsx,.xls" onChange={handleFileChange}
              className="block w-full text-sm text-muted-foreground file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-primary file:text-primary-foreground"
              data-testid="file-upload-input" />
            {file && (
              <div className="flex items-center space-x-2 text-sm mt-2">
                <FileSpreadsheet className="w-4 h-4 text-green-600" /><span>{file.name}</span>
              </div>
            )}
          </div>

          <Button onClick={handleUpload} disabled={!file || uploading} className="w-full btn-primary" data-testid="upload-button">
            {uploading ? 'Processing...' : mode === 'update' ? 'Upload & Update Stores' : 'Upload & Create Stores'}
          </Button>

          {/* Results */}
          {results && (
            <div className="border rounded-lg p-4 space-y-3">
              <h4 className="font-semibold text-sm">Results</h4>
              <div className="grid grid-cols-3 gap-3">
                <div className="text-center p-3 bg-secondary rounded-md">
                  <div className="text-2xl font-bold">{results.total}</div>
                  <div className="text-xs text-muted-foreground">Total Rows</div>
                </div>
                <div className="text-center p-3 bg-green-50 rounded-md">
                  <div className="text-2xl font-bold text-green-600">{results.success.length}</div>
                  <div className="text-xs text-muted-foreground">Success</div>
                </div>
                <div className="text-center p-3 bg-red-50 rounded-md">
                  <div className="text-2xl font-bold text-red-600">{results.errors.length}</div>
                  <div className="text-xs text-muted-foreground">Errors</div>
                </div>
              </div>
              {results.errors.length > 0 && (
                <div className="max-h-48 overflow-y-auto">
                  {results.errors.map((err, idx) => (
                    <div key={`err-${err.row}-${idx}`} className="flex items-start space-x-2 text-xs p-2 bg-red-50 rounded mb-1">
                      <XCircle className="w-3 h-3 text-red-600 mt-0.5 flex-shrink-0" />
                      <span><strong>Row {err.row}:</strong> {err.storeId} — {err.error}</span>
                    </div>
                  ))}
                </div>
              )}
              {results.success.length > 0 && (
                <div className="max-h-48 overflow-y-auto">
                  {results.success.slice(0, 5).map((s, idx) => (
                    <div key={s.storeId || `success-${idx}`} className="flex items-start space-x-2 text-xs p-2 bg-green-50 rounded mb-1">
                      <CheckCircle className="w-3 h-3 text-green-600 mt-0.5 flex-shrink-0" />
                      <span><strong>Row {s.row}:</strong> {s.storeId} {s.fieldsUpdated ? `— updated: ${s.fieldsUpdated.join(', ')}` : `— ${s.name}`}</span>
                    </div>
                  ))}
                  {results.success.length > 5 && <p className="text-xs text-muted-foreground text-center">...and {results.success.length - 5} more</p>}
                </div>
              )}
            </div>
          )}
        </div>

        {results && (
          <div className="flex justify-end"><Button onClick={handleClose}>Close</Button></div>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default BulkUploadStores;
