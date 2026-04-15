import { useRef, useState } from 'react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Button } from '@/components/ui/button';
import { AlertTriangle, Camera, Upload, RefreshCw } from 'lucide-react';
import { toast } from 'sonner';
import { compressImage } from '@/utils/imageCompression';

export const ResolutionSubmitDialog = ({ selectedResolution, onClose, onSubmit, submitting }) => {
  const [capturedImage, setCapturedImage] = useState(null);
  const [note, setNote] = useState('');
  const fileInputRef = useRef(null);

  const handleFileSelect = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const compressedBase64 = await compressImage(file, { maxWidth: 1920, maxHeight: 1920, quality: 0.8 });
      setCapturedImage(compressedBase64);
    } catch (error) {
      toast.error('Failed to process image');
    }
  };

  const handleClose = () => {
    setCapturedImage(null);
    setNote('');
    onClose();
  };

  const handleSubmit = () => {
    onSubmit(selectedResolution, capturedImage, note);
    setCapturedImage(null);
    setNote('');
  };

  return (
    <Dialog open={!!selectedResolution} onOpenChange={handleClose}>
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
            <div>
              <Label className="text-sm font-medium text-red-600">Original Failed Image</Label>
              <div className="mt-1 border rounded-lg overflow-hidden bg-gray-100 max-h-40">
                <img src={selectedResolution.originalImageUrl} alt="Original" className="w-full h-full object-contain" />
              </div>
              <p className="text-xs text-muted-foreground mt-1">
                AI found: {selectedResolution.foundSerials?.join(', ') || 'No serial detected'}
              </p>
            </div>

            <div className="p-3 bg-yellow-50 rounded-lg border border-yellow-200">
              <p className="text-sm font-medium">Find the box with this serial number:</p>
              <p className="text-2xl font-mono font-bold text-center mt-2">{selectedResolution.expectedSerial}</p>
            </div>

            <div>
              <Label className="text-sm font-medium">New Photo</Label>
              <input type="file" accept="image/*" capture="environment" ref={fileInputRef} onChange={handleFileSelect} className="hidden" />
              {capturedImage ? (
                <div className="mt-2 space-y-2">
                  <div className="border-2 border-green-300 rounded-lg overflow-hidden bg-gray-100">
                    <img src={capturedImage} alt="New capture" className="w-full max-h-48 object-contain" />
                  </div>
                  <Button variant="outline" size="sm" onClick={() => fileInputRef.current?.click()} className="w-full">
                    <Camera className="w-4 h-4 mr-2" />Retake Photo
                  </Button>
                </div>
              ) : (
                <Button variant="outline" onClick={() => fileInputRef.current?.click()} className="w-full mt-2 h-24 border-dashed">
                  <div className="flex flex-col items-center gap-2"><Camera className="w-8 h-8" /><span>Take Photo of Box</span></div>
                </Button>
              )}
            </div>

            <div>
              <Label className="text-sm font-medium">Note (Optional)</Label>
              <Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add any notes for the Retail Head..." rows={2} className="mt-1" />
            </div>

            <Button onClick={handleSubmit} disabled={!capturedImage || submitting} className="w-full">
              {submitting ? (<><RefreshCw className="w-4 h-4 mr-2 animate-spin" />Submitting...</>) : (<><Upload className="w-4 h-4 mr-2" />Submit for Review</>)}
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
