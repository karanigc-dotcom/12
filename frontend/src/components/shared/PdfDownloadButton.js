import { useState } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { toast } from 'sonner';
import { FileText } from 'lucide-react';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const PdfDownloadButton = ({ endpoint, filename, label = "PDF", size = "sm", variant = "outline", className = "", testId }) => {
  const [loading, setLoading] = useState(false);

  const handleDownload = async () => {
    setLoading(true);
    try {
      const response = await axios.get(`${API}${endpoint}`, { responseType: 'blob' });

      // Verify we got a real PDF, not an error HTML page
      const blob = response.data;
      if (blob.size < 100 || blob.type === 'text/html') {
        toast.error('PDF generation failed — server returned invalid data');
        return;
      }

      const url = window.URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = filename || 'report.pdf';
      link.style.display = 'none';
      document.body.appendChild(link);
      link.click();

      // Delay cleanup so the browser has time to start the download
      setTimeout(() => {
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
      }, 1000);

      toast.success('PDF downloaded');
    } catch (err) {
      const status = err.response?.status;
      if (status === 401) {
        toast.error('Session expired — please login again');
      } else {
        toast.error('Failed to download PDF');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Button
      variant={variant}
      size={size}
      onClick={handleDownload}
      disabled={loading}
      className={className}
      data-testid={testId || 'pdf-download-btn'}
    >
      <FileText className="w-4 h-4 mr-1" />
      {loading ? 'Generating...' : label}
    </Button>
  );
};

export default PdfDownloadButton;
