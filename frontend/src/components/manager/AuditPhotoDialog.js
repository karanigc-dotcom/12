import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Camera, MapPin } from 'lucide-react';

const AuditPhotoDialog = ({ open, onClose, mobile, uploadedImage, setUploadedImage, uploading, onImageUpload, onSubmit }) => (
  <Dialog open={open} onOpenChange={onClose}>
    <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
      <DialogHeader>
        <DialogTitle>Submit Audit Photo</DialogTitle>
        <DialogDescription>Take a photo of the mobile phone showing its serial number</DialogDescription>
      </DialogHeader>
      {mobile && (
        <div className="space-y-4">
          <div className="p-4 bg-secondary rounded-lg">
            <div className="font-semibold text-lg">{mobile.modelName}</div>
            <div className="mt-3 p-3 bg-white rounded border">
              <div className="text-xs text-muted-foreground mb-1">Serial Number to Match:</div>
              <div className="font-mono text-lg font-bold tracking-wider break-all select-all text-primary">{mobile.serialNumber}</div>
            </div>
            <p className="text-xs text-muted-foreground mt-2">Take a photo showing this serial number on the device</p>
          </div>

          <div className="border-2 border-dashed rounded-lg p-6 text-center">
            {uploadedImage ? (
              <div className="space-y-3">
                <img src={uploadedImage} alt="Uploaded" className="max-h-48 mx-auto rounded-lg" />
                <Button variant="outline" size="sm" onClick={() => setUploadedImage(null)}>Remove & Retake</Button>
              </div>
            ) : (
              <div className="space-y-3">
                <Camera className="w-12 h-12 mx-auto text-muted-foreground" />
                <div>
                  <label className="cursor-pointer">
                    <input type="file" accept="image/*" capture="environment" onChange={onImageUpload} className="hidden" disabled={uploading} />
                    <Button asChild disabled={uploading}><span>{uploading ? 'Uploading...' : 'Take Photo'}</span></Button>
                  </label>
                </div>
                <p className="text-xs text-muted-foreground">Ensure serial number is clearly visible</p>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 p-3 bg-blue-50 rounded-lg text-sm text-blue-700">
            <MapPin className="w-4 h-4 flex-shrink-0" /><span>Your location will be verified when you submit</span>
          </div>

          <div className="flex space-x-3">
            <Button variant="outline" onClick={onClose} className="flex-1">Cancel</Button>
            <Button onClick={onSubmit} disabled={!uploadedImage} className="flex-1 btn-primary">Submit Audit</Button>
          </div>
        </div>
      )}
    </DialogContent>
  </Dialog>
);

export default AuditPhotoDialog;
