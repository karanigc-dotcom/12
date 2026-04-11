import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { toast } from 'sonner';
import { Smartphone, Upload, Download, FileSpreadsheet, XCircle } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const AuditUploadDialog = ({ open, onOpenChange, onUploadComplete }) => {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResults, setUploadResults] = useState(null);

  const handleDownloadTemplate = async () => {
    try {
      const response = await axios.get(`${API}/admin/download-inventory-template`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'mobile_inventory_template.xlsx');
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast.success('Template downloaded');
    } catch (err) { toast.error('Failed to download template'); }
  };

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (selectedFile) {
      if (!selectedFile.name.endsWith('.xlsx') && !selectedFile.name.endsWith('.xls')) {
        toast.error('Please select an Excel file');
        return;
      }
      setFile(selectedFile);
      setUploadResults(null);
    }
  };

  const handleUpload = async () => {
    if (!file) { toast.error('Please select a file'); return; }
    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    try {
      const response = await axios.post(`${API}/admin/upload-mobile-inventory`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setUploadResults(response.data);
      if (response.data.success.length > 0) {
        toast.success(`${response.data.success.length} phones uploaded, audit tasks generated`);
        onUploadComplete?.();
      }
      if (response.data.errors.length > 0) toast.error(`${response.data.errors.length} rows had errors`);
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Upload failed');
    } finally { setUploading(false); }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Smartphone className="w-5 h-5" />Upload Daily Mobile Inventory
          </DialogTitle>
          <DialogDescription>
            Upload stock sheet with StoreCode, ModelName, and SerialNumber. This will generate random audit tasks for each store.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="border rounded-lg p-4 bg-secondary">
            <div className="flex justify-between items-start">
              <div>
                <h4 className="font-semibold text-sm">Step 1: Download Template</h4>
                <p className="text-xs text-muted-foreground mt-1">Get the Excel template with correct columns</p>
              </div>
              <Button size="sm" variant="outline" onClick={handleDownloadTemplate}>
                <Download className="w-4 h-4 mr-2" />Template
              </Button>
            </div>
          </div>
          <div className="border rounded-lg p-4">
            <h4 className="font-semibold text-sm mb-3">Step 2: Upload Stock Sheet</h4>
            <input type="file" accept=".xlsx,.xls" onChange={handleFileChange}
              className="block w-full text-sm text-muted-foreground file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-primary file:text-primary-foreground" />
            {file && (
              <div className="flex items-center gap-2 mt-2 text-sm">
                <FileSpreadsheet className="w-4 h-4 text-green-600" /><span>{file.name}</span>
              </div>
            )}
          </div>
          <Button onClick={handleUpload} disabled={!file || uploading} className="w-full">
            {uploading ? 'Uploading...' : 'Upload & Generate Audit Tasks'}
          </Button>
          {uploadResults && (
            <div className="border rounded-lg p-4 space-y-3">
              <h4 className="font-semibold text-sm">Upload Results</h4>
              <div className="grid grid-cols-3 gap-3">
                <div className="text-center p-3 bg-secondary rounded-md">
                  <div className="text-2xl font-bold">{uploadResults.total}</div>
                  <div className="text-xs text-muted-foreground">Total Rows</div>
                </div>
                <div className="text-center p-3 bg-green-50 rounded-md">
                  <div className="text-2xl font-bold text-green-600">{uploadResults.success.length}</div>
                  <div className="text-xs text-muted-foreground">Uploaded</div>
                </div>
                <div className="text-center p-3 bg-red-50 rounded-md">
                  <div className="text-2xl font-bold text-red-600">{uploadResults.errors.length}</div>
                  <div className="text-xs text-muted-foreground">Errors</div>
                </div>
              </div>
              {uploadResults.errors.length > 0 && (
                <div className="max-h-32 overflow-y-auto">
                  {uploadResults.errors.map((err, idx) => (
                    <div key={`err-${err.row || idx}`} className="flex items-center gap-2 text-xs p-2 bg-red-50 rounded mb-1">
                      <XCircle className="w-3 h-3 text-red-600" />
                      <span>Row {err.row}: {err.error}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default AuditUploadDialog;
