import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Upload, MapPin } from 'lucide-react';

const SubmitTaskDialog = ({
  task,
  onClose,
  uploadedImages,
  onImageUpload,
  uploading,
  textResponse,
  onTextChange,
  onSubmit,
  submitting,
}) => {
  return (
    <Dialog open={!!task} onOpenChange={onClose}>
      <DialogContent data-testid="submit-task-dialog">
        <DialogHeader>
          <DialogTitle>{task?.title}</DialogTitle>
          <DialogDescription>{task?.description}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {task?.requiresImages && (
            <div className="space-y-3">
              <Label>Upload Images (Max {task.maxImages})</Label>
              <div className="grid grid-cols-3 gap-3">
                {uploadedImages.map((img, idx) => (
                  <div key={`upload-${idx}`} className="image-preview aspect-square">
                    <img src={img} alt={`Upload ${idx + 1}`} />
                  </div>
                ))}
                {uploadedImages.length < task.maxImages && (
                  <label className="aspect-square border-2 border-dashed border-border rounded-xl flex flex-col items-center justify-center cursor-pointer hover:bg-secondary transition-colors">
                    <Upload className="w-6 h-6 text-muted-foreground" />
                    <span className="text-xs text-muted-foreground mt-1">Capture</span>
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      multiple
                      onChange={onImageUpload}
                      className="hidden"
                      disabled={uploading}
                      data-testid="image-upload-input"
                    />
                  </label>
                )}
              </div>
            </div>
          )}

          {task?.requiresText && (
            <div className="space-y-2">
              <Label className="font-medium">{task.textPrompt || 'Your Response'}</Label>
              <Textarea
                value={textResponse}
                onChange={(e) => onTextChange(e.target.value)}
                placeholder="Type your answer here..."
                rows={3}
                data-testid="text-response-input"
              />
            </div>
          )}

          <div className="flex items-center gap-2 p-3 bg-blue-50 rounded-lg text-sm text-blue-700">
            <MapPin className="w-4 h-4 flex-shrink-0" />
            <span>Your location will be verified when you submit. Make sure you're at the store.</span>
          </div>

          <div className="flex space-x-3">
            <Button variant="outline" onClick={onClose} className="flex-1" data-testid="cancel-submit-button">
              Cancel
            </Button>
            <Button onClick={onSubmit} disabled={submitting || uploading} className="flex-1 btn-primary" data-testid="confirm-submit-button">
              {submitting ? 'Submitting...' : 'Submit'}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default SubmitTaskDialog;
