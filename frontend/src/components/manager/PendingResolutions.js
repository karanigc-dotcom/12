import { useState, useEffect } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { format } from 'date-fns';
import { 
  AlertTriangle, 
  Camera,
  RefreshCw,
  Smartphone,
  Calendar,
} from 'lucide-react';
import { devLog } from '@/utils/logger';
import { ResolutionSubmitDialog } from './ResolutionSubmitDialog';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const PendingResolutions = () => {
  const [resolutions, setResolutions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedResolution, setSelectedResolution] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchResolutions();
  }, []);

  const fetchResolutions = async () => {
    setLoading(true);
    try {
      const response = await axios.get(`${API}/manager/pending-resolutions`);
      setResolutions(response.data.resolutions || []);
    } catch (error) {
      toast.error('Failed to load pending resolutions');
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitResolution = async (resolution, capturedImage, note) => {
    if (!resolution || !capturedImage) {
      toast.error('Please capture a photo first');
      return;
    }

    setSubmitting(true);
    try {
      let latitude = null;
      let longitude = null;
      
      try {
        const position = await new Promise((resolve, reject) => {
          navigator.geolocation.getCurrentPosition(resolve, reject, {
            enableHighAccuracy: true,
            timeout: 10000
          });
        });
        latitude = position.coords.latitude;
        longitude = position.coords.longitude;
      } catch (geoError) {
        devLog('Location unavailable:', geoError.message);
      }

      const response = await axios.post(`${API}/manager/submit-resolution`, {
        resolution_id: resolution.id,
        image_url: capturedImage,
        note: note || null,
        latitude,
        longitude
      });

      if (response.data.autoVerified) {
        toast.success('Photo submitted and AI verified! Awaiting Retail Head approval.');
      } else {
        toast.success('Photo submitted for Retail Head review');
      }

      setSelectedResolution(null);
      fetchResolutions();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to submit resolution');
    } finally {
      setSubmitting(false);
    }
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'pending':
        return <Badge variant="outline" className="bg-red-100 text-red-800 border-red-300">Action Required</Badge>;
      case 'rejected':
        return <Badge variant="outline" className="bg-orange-100 text-orange-800 border-orange-300">Resubmit Required</Badge>;
      case 'resolution_submitted':
        return <Badge variant="outline" className="bg-blue-100 text-blue-800 border-blue-300">Pending Review</Badge>;
      default:
        return <Badge variant="outline">{status}</Badge>;
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-8">
        <RefreshCw className="w-6 h-6 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (resolutions.length === 0) {
    return null; // Don't show anything if no pending resolutions
  }

  return (
    <div className="mb-6">
      <Card className="border-red-200 bg-red-50">
        <CardHeader className="pb-3">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-red-500" />
            <CardTitle className="text-lg text-red-800">
              Failed Audit Resolutions ({resolutions.length})
            </CardTitle>
          </div>
          <CardDescription className="text-red-700">
            {resolutions.some(r => r.status === 'resolution_submitted')
              ? 'Some resolutions are awaiting review. Others need corrected photos.'
              : 'These audits failed verification. Please submit corrected photos.'}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {resolutions.map((resolution) => {
            const awaitingReview = resolution.status === 'resolution_submitted';
            return (
              <div
                key={resolution.id}
                className={`p-3 rounded-lg border cursor-pointer hover:shadow-md transition-shadow ${
                  awaitingReview ? 'bg-blue-50 border-blue-200' : 'bg-white border-red-200'
                }`}
                onClick={() => !awaitingReview && setSelectedResolution(resolution)}
                data-testid={`resolution-${resolution.id}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1 space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Smartphone className="w-4 h-4 text-muted-foreground" />
                      <span className="font-semibold">{resolution.modelName}</span>
                      {getStatusBadge(resolution.status)}
                    </div>
                    
                    <div className="text-sm">
                      <span className="text-muted-foreground">Expected Serial: </span>
                      <span className="font-mono font-bold text-red-600">{resolution.expectedSerial}</span>
                    </div>
                    
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      <Calendar className="w-3 h-3" />
                      <span>Audit Date: {format(new Date(resolution.auditDate), 'MMM d, yyyy')}</span>
                    </div>

                    {awaitingReview && (
                      <p className="text-xs text-blue-600 mt-1">
                        Your photo has been submitted and is waiting for Retail Head review.
                      </p>
                    )}
                  </div>
                  
                  {!awaitingReview && (
                    <Button size="sm" variant="destructive" data-testid={`fix-btn-${resolution.id}`}>
                      <Camera className="w-4 h-4 mr-1" />
                      Fix
                    </Button>
                  )}
                </div>
              </div>
            );
          })}
        </CardContent>
      </Card>

      <ResolutionSubmitDialog
        selectedResolution={selectedResolution}
        onClose={() => setSelectedResolution(null)}
        onSubmit={handleSubmitResolution}
        submitting={submitting}
      />
    </div>
  );
};

export default PendingResolutions;
