import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { toast } from 'sonner';
import { Link2, Download, CheckCircle, XCircle, FileSpreadsheet } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const BulkUpdateMapsLinks = ({ onUploadComplete }) => {
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [results, setResults] = useState(null);

  const handleExportStores = async () => {
    try {
      const response = await axios.get(`${API}/admin/export-stores-for-maps-links`, {
        responseType: 'blob',
      });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'stores_maps_links.xlsx');
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success('Template downloaded — green cells are stores still missing a Maps link');
    } catch (error) {
      // axios is configured with responseType: 'blob', so a JSON error body
      // arrives as a Blob — surface the actual server message so admins can
      // see what went wrong instead of a generic "Failed to export".
      let detail = error.response?.statusText || error.message || 'Unknown error';
      try {
        if (error.response?.data instanceof Blob) {
          const txt = await error.response.data.text();
          const parsed = JSON.parse(txt);
          detail = parsed.detail || txt;
        }
      } catch {
        // Blob wasn't JSON — fall through to the statusText/message we already captured.
      }
      toast.error(`Export failed: ${detail}`);
    }
  };

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (selectedFile) {
      if (!selectedFile.name.endsWith('.xlsx') && !selectedFile.name.endsWith('.xls')) {
        toast.error('Please select an Excel file (.xlsx or .xls)');
        return;
      }
      setFile(selectedFile);
      setResults(null);
    }
  };

  const handleUpload = async () => {
    if (!file) {
      toast.error('Please select a file first');
      return;
    }
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    try {
      const response = await axios.post(`${API}/admin/bulk-update-maps-links`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setResults(response.data);
      if (response.data.success.length > 0) {
        toast.success(`${response.data.success.length} stores updated with Maps links`);
        onUploadComplete?.();
      }
      if (response.data.errors.length > 0) {
        toast.error(`${response.data.errors.length} rows failed — see details below`);
      }
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to upload file');
    } finally {
      setUploading(false);
    }
  };

  const handleClose = () => {
    setOpen(false);
    setFile(null);
    setResults(null);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" data-testid="bulk-update-maps-links-button">
          <Link2 className="w-4 h-4 mr-2" />
          Bulk Update Maps Links
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-3xl" data-testid="bulk-update-maps-links-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Link2 className="w-5 h-5" />
            Bulk Update Store Google Maps Links
          </DialogTitle>
          <DialogDescription>
            These links are shared by the Instagram bot — customers tap and see the store photo + directions
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="border border-border rounded-lg p-4 bg-secondary">
            <div className="flex items-start justify-between">
              <div className="flex-1">
                <h4 className="font-semibold text-sm mb-1">Step 1: Download Template</h4>
                <p className="text-xs text-muted-foreground">
                  Excel pre-filled with all stores. Green cells = stores missing a Maps link.
                </p>
                <p className="text-xs text-blue-600 mt-1">
                  Tip: On Google Maps, open the store → tap <strong>Share → Copy Link</strong> → paste into the Excel cell.
                </p>
              </div>
              <Button onClick={handleExportStores} size="sm" variant="outline" data-testid="export-maps-links-button">
                <Download className="w-4 h-4 mr-2" />
                Download Template
              </Button>
            </div>
          </div>

          <div className="border border-border rounded-lg p-4">
            <h4 className="font-semibold text-sm mb-3">Step 2: Upload Filled Excel</h4>
            <div className="space-y-3">
              <div>
                <Label htmlFor="maps-link-file-upload" className="text-sm">
                  Select Excel File with Maps Links
                </Label>
                <input
                  id="maps-link-file-upload"
                  type="file"
                  accept=".xlsx,.xls"
                  onChange={handleFileChange}
                  className="mt-2 block w-full text-sm text-muted-foreground file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-primary file:text-primary-foreground hover:file:bg-primary/90"
                  data-testid="maps-link-file-upload-input"
                />
              </div>
              {file && (
                <div className="flex items-center space-x-2 text-sm">
                  <FileSpreadsheet className="w-4 h-4 text-green-600" />
                  <span>{file.name}</span>
                  <span className="text-muted-foreground">({(file.size / 1024).toFixed(2)} KB)</span>
                </div>
              )}
            </div>
          </div>

          <Button
            onClick={handleUpload}
            disabled={!file || uploading}
            className="w-full btn-primary"
            data-testid="upload-maps-links-button"
          >
            {uploading ? 'Updating...' : 'Upload and Update Maps Links'}
          </Button>

          {results && (
            <div className="border border-border rounded-lg p-4 space-y-3">
              <h4 className="font-semibold text-sm">Update Results</h4>
              <div className="grid grid-cols-3 gap-3">
                <div className="text-center p-3 bg-secondary rounded-md">
                  <div className="text-2xl font-bold">{results.total}</div>
                  <div className="text-xs text-muted-foreground">Total Rows</div>
                </div>
                <div className="text-center p-3 bg-green-50 rounded-md">
                  <div className="text-2xl font-bold text-green-600">{results.success.length}</div>
                  <div className="text-xs text-muted-foreground">Updated</div>
                </div>
                <div className="text-center p-3 bg-red-50 rounded-md">
                  <div className="text-2xl font-bold text-red-600">{results.errors.length}</div>
                  <div className="text-xs text-muted-foreground">Errors</div>
                </div>
              </div>

              {results.errors.length > 0 && (
                <div className="max-h-48 overflow-y-auto">
                  <h5 className="text-xs font-semibold mb-2 text-red-600">Error Details:</h5>
                  <div className="space-y-1">
                    {results.errors.map((error, idx) => (
                      <div key={`err-${error.row || idx}`} className="flex items-start space-x-2 text-xs p-2 bg-red-50 rounded">
                        <XCircle className="w-3 h-3 text-red-600 mt-0.5 flex-shrink-0" />
                        <div>
                          <span className="font-medium">Row {error.row}:</span> {error.storeId} — {error.error}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {results.success.length > 0 && (
                <div className="max-h-48 overflow-y-auto">
                  <h5 className="text-xs font-semibold mb-2 text-green-600">Successfully Updated:</h5>
                  <div className="space-y-1">
                    {results.success.slice(0, 5).map((success, idx) => (
                      <div key={success.storeId || `ok-${idx}`} className="flex items-start space-x-2 text-xs p-2 bg-green-50 rounded">
                        <CheckCircle className="w-3 h-3 text-green-600 mt-0.5 flex-shrink-0" />
                        <div>
                          <span className="font-medium">{success.storeId}:</span>
                          <a href={success.mapsLink} target="_blank" rel="noreferrer" className="ml-1 text-blue-600 underline truncate">
                            {success.mapsLink.length > 60 ? `${success.mapsLink.slice(0, 60)}…` : success.mapsLink}
                          </a>
                        </div>
                      </div>
                    ))}
                    {results.success.length > 5 && (
                      <div className="text-xs text-muted-foreground text-center">
                        ...and {results.success.length - 5} more
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {results && (
          <div className="flex justify-end">
            <Button onClick={handleClose} data-testid="close-maps-links-button">Close</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default BulkUpdateMapsLinks;
