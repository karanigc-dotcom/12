import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { toast } from 'sonner';
import { Upload, Download, CheckCircle, XCircle, FileSpreadsheet } from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const BulkUploadUsers = ({ onUploadComplete }) => {
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [results, setResults] = useState(null);
  const [mode, setMode] = useState('create');

  const handleDownloadTemplate = async () => {
    try {
      const response = await axios.get(`${API}/admin/download-template/users`, {
        responseType: 'blob',
      });
      
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'users_template.xlsx');
      document.body.appendChild(link);
      link.click();
      link.remove();
      
      toast.success('Template downloaded successfully');
    } catch (error) {
      toast.error('Failed to download template');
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
      const response = await axios.post(
        `${API}/admin/bulk-upload-users?mode=${mode}`,
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } },
      );

      setResults(response.data);
      const created = response.data.created || 0;
      const updated = response.data.updated || 0;
      const errors = response.data.errors?.length || 0;
      if (created || updated) {
        const msg = mode === 'update'
          ? `${updated} updated · ${response.data.skipped || 0} skipped · ${errors} errors`
          : `${created} created · ${response.data.skipped || 0} skipped · ${errors} errors`;
        toast.success(msg);
        onUploadComplete?.();
      }
      if (errors > 0 && !created && !updated) {
        toast.error(`${errors} rows failed`);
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
        <Button variant="outline" data-testid="bulk-upload-users-button">
          <Upload className="w-4 h-4 mr-2" />
          Bulk Upload
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-3xl" data-testid="bulk-upload-users-dialog">
        <DialogHeader>
          <DialogTitle>Bulk Upload Users</DialogTitle>
          <DialogDescription>
            Upload an Excel file to create multiple users at once
          </DialogDescription>
        </DialogHeader>
        
        <div className="space-y-4">
          {/* Mode selector */}
          <div className="border border-border rounded-lg p-4">
            <h4 className="font-semibold text-sm mb-3">Step 1: Choose mode</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <label
                className={`flex items-start gap-2 p-3 border rounded-md cursor-pointer transition-colors ${mode === 'create' ? 'border-primary bg-primary/5' : 'border-border'}`}
                data-testid="bulk-upload-mode-create"
              >
                <input
                  type="radio"
                  name="bulk-mode"
                  value="create"
                  checked={mode === 'create'}
                  onChange={() => setMode('create')}
                  className="mt-0.5"
                />
                <div>
                  <p className="text-sm font-medium">Create new users</p>
                  <p className="text-xs text-muted-foreground">Insert rows whose email doesn't exist yet. Skips dupes.</p>
                </div>
              </label>
              <label
                className={`flex items-start gap-2 p-3 border rounded-md cursor-pointer transition-colors ${mode === 'update' ? 'border-primary bg-primary/5' : 'border-border'}`}
                data-testid="bulk-upload-mode-update"
              >
                <input
                  type="radio"
                  name="bulk-mode"
                  value="update"
                  checked={mode === 'update'}
                  onChange={() => setMode('update')}
                  className="mt-0.5"
                />
                <div>
                  <p className="text-sm font-medium">Update existing users</p>
                  <p className="text-xs text-muted-foreground">Match by email. Only the columns you fill (e.g. Mobile) are updated. NEVER creates new users.</p>
                </div>
              </label>
            </div>
          </div>

          {/* Download Template */}
          <div className="border border-border rounded-lg p-4 bg-secondary">
            <div className="flex items-start justify-between">
              <div className="flex-1">
                <h4 className="font-semibold text-sm mb-1">Step 2: Download Template</h4>
                <p className="text-xs text-muted-foreground">
                  {mode === 'update'
                    ? 'For Update mode, only Email + the column(s) you want to change are required. Leave other cells blank.'
                    : 'Download the Excel template with sample data and required columns.'}
                </p>
              </div>
              <Button
                onClick={handleDownloadTemplate}
                size="sm"
                variant="outline"
                data-testid="download-template-button"
              >
                <Download className="w-4 h-4 mr-2" />
                Download
              </Button>
            </div>
          </div>

          {/* Upload File */}
          <div className="border border-border rounded-lg p-4">
            <h4 className="font-semibold text-sm mb-3">Step 3: Upload Filled Template</h4>
            <div className="space-y-3">
              <div>
                <Label htmlFor="file-upload" className="text-sm">
                  Select Excel File (.xlsx or .xls)
                </Label>
                <input
                  id="file-upload"
                  type="file"
                  accept=".xlsx,.xls"
                  onChange={handleFileChange}
                  className="mt-2 block w-full text-sm text-muted-foreground file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-primary file:text-primary-foreground hover:file:bg-primary/90"
                  data-testid="file-upload-input"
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

          {/* Upload Button */}
          <Button
            onClick={handleUpload}
            disabled={!file || uploading}
            className="w-full btn-primary"
            data-testid="upload-button"
          >
            {uploading ? 'Uploading...' : (mode === 'update' ? 'Update Users' : 'Create Users')}
          </Button>

          {/* Results */}
          {results && (
            <div className="border border-border rounded-lg p-4 space-y-3">
              <h4 className="font-semibold text-sm">Upload Results ({results.mode || 'create'} mode)</h4>

              <div className="grid grid-cols-4 gap-3">
                <div className="text-center p-3 bg-secondary rounded-md">
                  <div className="text-2xl font-bold">{results.total ?? 0}</div>
                  <div className="text-xs text-muted-foreground">Total Rows</div>
                </div>
                <div className="text-center p-3 bg-green-50 rounded-md">
                  <div className="text-2xl font-bold text-green-600">{(results.mode === 'update' ? results.updated : results.created) ?? 0}</div>
                  <div className="text-xs text-muted-foreground">{results.mode === 'update' ? 'Updated' : 'Created'}</div>
                </div>
                <div className="text-center p-3 bg-amber-50 rounded-md">
                  <div className="text-2xl font-bold text-amber-700">{results.skipped ?? 0}</div>
                  <div className="text-xs text-muted-foreground">Skipped</div>
                </div>
                <div className="text-center p-3 bg-red-50 rounded-md">
                  <div className="text-2xl font-bold text-red-600">{results.errors?.length ?? 0}</div>
                  <div className="text-xs text-muted-foreground">Errors</div>
                </div>
              </div>

              {results.errors?.length > 0 && (
                <div className="max-h-48 overflow-y-auto">
                  <h5 className="text-xs font-semibold mb-2 text-red-600">Error details:</h5>
                  <div className="space-y-1">
                    {results.errors.map((error, idx) => (
                      <div key={`err-${error.row}-${idx}`} className="flex items-start space-x-2 text-xs p-2 bg-red-50 rounded">
                        <XCircle className="w-3 h-3 text-red-600 mt-0.5 flex-shrink-0" />
                        <div>
                          <span className="font-medium">Row {error.row}:</span> {error.email} — {error.error}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {results && (
          <div className="flex justify-end">
            <Button onClick={handleClose} data-testid="close-button">
              Close
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};

export default BulkUploadUsers;
