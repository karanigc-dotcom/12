import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { toast } from 'sonner';
import { format } from 'date-fns';
import { 
  AlertTriangle, 
  CheckCircle, 
  XCircle, 
  Camera,
  Upload,
  RefreshCw,
  Smartphone,
  Calendar,
  Image as ImageIcon
} from 'lucide-react';
import { compressImage } from '@/utils/imageCompression';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const PendingResolutions = () => {
  const [resolutions, setResolutions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedResolution, setSelectedResolution] = useState(null);
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [capturedImage, setCapturedImage] = useState(null);
  const fileInputRef = useRef(null);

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

  const handleFileSelect = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    try {
      // Compress the image - returns base64 string directly
      const compressedBase64 = await compressImage(file, {
        maxWidth: 1920,
        maxHeight: 1920,
        quality: 0.8
      });
      
      setCapturedImage(compressedBase64);
    } catch (error) {
      console.error('Image processing error:', error);
      toast.error('Failed to process image');
    }
  };

  const handleSubmitResolution = async () => {
    if (!selectedResolution || !capturedImage) {
      toast.error('Please capture a photo first');
      return;
    }

    setSubmitting(true);
    try {
      // Get current location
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
        console.warn('Could not get location:', geoError);
      }

      const response = await axios.post(`${API}/manager/submit-resolution`, {
        resolution_id: selectedResolution.id,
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
      setCapturedImage(null);
      setNote('');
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

      {/* Resolution Submission Dialog */}
      <Dialog open={!!selectedResolution} onOpenChange={() => {
        setSelectedResolution(null);
        setCapturedImage(null);
        setNote('');
      }}>
        <DialogContent className="max-w-lg" data-testid="resolution-dialog">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-red-500" />
              Submit Corrected Photo
            </DialogTitle>
            <DialogDescription>
              {selectedResolution?.modelName} - Serial: {selectedResolution?.expectedSerial}
            </DialogDescription>
          </DialogHeader>

          {selectedResolution && (
            <div className="space-y-4">
              {/* Original Image */}
              <div>
                <Label className="text-sm font-medium text-red-600">Original Failed Image</Label>
                <div className="mt-1 border rounded-lg overflow-hidden bg-gray-100 max-h-40">
                  <img 
                    src={selectedResolution.originalImageUrl} 
                    alt="Original" 
                    className="w-full h-full object-contain"
                  />
                </div>
                <p className="text-xs text-muted-foreground mt-1">
                  AI found: {selectedResolution.foundSerials?.join(', ') || 'No serial detected'}
                </p>
              </div>

              {/* Expected Serial */}
              <div className="p-3 bg-yellow-50 rounded-lg border border-yellow-200">
                <p className="text-sm font-medium">Find the box with this serial number:</p>
                <p className="text-2xl font-mono font-bold text-center mt-2">{selectedResolution.expectedSerial}</p>
              </div>

              {/* New Photo */}
              <div>
                <Label className="text-sm font-medium">New Photo</Label>
                <input
                  type="file"
                  accept="image/*"
                  capture="environment"
                  ref={fileInputRef}
                  onChange={handleFileSelect}
                  className="hidden"
                />
                
                {capturedImage ? (
                  <div className="mt-2 space-y-2">
                    <div className="border-2 border-green-300 rounded-lg overflow-hidden bg-gray-100">
                      <img 
                        src={capturedImage} 
                        alt="New capture" 
                        className="w-full max-h-48 object-contain"
                      />
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => fileInputRef.current?.click()}
                      className="w-full"
                    >
                      <Camera className="w-4 h-4 mr-2" />
                      Retake Photo
                    </Button>
                  </div>
                ) : (
                  <Button
                    variant="outline"
                    onClick={() => fileInputRef.current?.click()}
                    className="w-full mt-2 h-24 border-dashed"
                  >
                    <div className="flex flex-col items-center gap-2">
                      <Camera className="w-8 h-8" />
                      <span>Take Photo of Box</span>
                    </div>
                  </Button>
                )}
              </div>

              {/* Note */}
              <div>
                <Label className="text-sm font-medium">Note (Optional)</Label>
                <Textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Add any notes for the Retail Head..."
                  rows={2}
                  className="mt-1"
                />
              </div>

              {/* Submit Button */}
              <Button
                onClick={handleSubmitResolution}
                disabled={!capturedImage || submitting}
                className="w-full"
              >
                {submitting ? (
                  <>
                    <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                    Submitting...
                  </>
                ) : (
                  <>
                    <Upload className="w-4 h-4 mr-2" />
                    Submit for Review
                  </>
                )}
              </Button>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default PendingResolutions;
