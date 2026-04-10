import { format } from 'date-fns';
import { Button } from '@/components/ui/button';
import { Calendar } from '@/components/ui/calendar';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Calendar as CalendarIcon, CalendarRange, Filter } from 'lucide-react';
import { cn } from '@/lib/utils';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';

const TaskSummaryFilters = ({
  dateMode, setDateMode,
  selectedDate, setSelectedDate,
  rangeFrom, setRangeFrom,
  rangeTo, setRangeTo,
  selectedRetailHead, setSelectedRetailHead,
  retailHeads,
  today,
  apiPrefix,
}) => {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {/* Date mode toggle */}
      <div className="flex border rounded-md overflow-hidden" data-testid="date-mode-toggle">
        <button
          className={cn(
            'px-3 py-1.5 text-xs font-medium transition-colors',
            dateMode === 'single'
              ? 'bg-primary text-primary-foreground'
              : 'bg-muted text-muted-foreground hover:bg-muted/80'
          )}
          onClick={() => setDateMode('single')}
          data-testid="date-mode-single"
        >
          <CalendarIcon className="w-3 h-3 inline mr-1" /> Single Date
        </button>
        <button
          className={cn(
            'px-3 py-1.5 text-xs font-medium transition-colors',
            dateMode === 'range'
              ? 'bg-primary text-primary-foreground'
              : 'bg-muted text-muted-foreground hover:bg-muted/80'
          )}
          onClick={() => setDateMode('range')}
          data-testid="date-mode-range"
        >
          <CalendarRange className="w-3 h-3 inline mr-1" /> Date Range
        </button>
      </div>

      {/* Date Pickers */}
      {dateMode === 'single' ? (
        <Popover>
          <PopoverTrigger asChild>
            <Button variant="outline" size="sm" className="w-[200px] justify-start text-left font-normal" data-testid="date-picker-single">
              <CalendarIcon className="mr-2 h-4 w-4" />
              {format(selectedDate, 'MMM dd, yyyy')}
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-auto p-0" align="start">
            <Calendar mode="single" selected={selectedDate} onSelect={(d) => d && setSelectedDate(d)} disabled={(d) => d > today} initialFocus />
          </PopoverContent>
        </Popover>
      ) : (
        <div className="flex items-center gap-2">
          <Popover>
            <PopoverTrigger asChild>
              <Button variant="outline" size="sm" className="w-[160px] justify-start text-left font-normal" data-testid="date-picker-range-from">
                <CalendarIcon className="mr-2 h-4 w-4" />
                {format(rangeFrom, 'MMM dd, yyyy')}
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-0" align="start">
              <Calendar mode="single" selected={rangeFrom} onSelect={(d) => d && setRangeFrom(d)} disabled={(d) => d > rangeTo || d > today} initialFocus />
            </PopoverContent>
          </Popover>
          <span className="text-muted-foreground text-sm">to</span>
          <Popover>
            <PopoverTrigger asChild>
              <Button variant="outline" size="sm" className="w-[160px] justify-start text-left font-normal" data-testid="date-picker-range-to">
                <CalendarIcon className="mr-2 h-4 w-4" />
                {format(rangeTo, 'MMM dd, yyyy')}
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-0" align="start">
              <Calendar mode="single" selected={rangeTo} onSelect={(d) => d && setRangeTo(d)} disabled={(d) => d < rangeFrom || d > today} initialFocus />
            </PopoverContent>
          </Popover>
        </div>
      )}

      {/* Divider */}
      <div className="h-6 w-px bg-border hidden md:block" />

      {/* Retail Head Filter */}
      <div className="flex items-center gap-2">
        <Filter className="w-4 h-4 text-muted-foreground" />
        <Select value={selectedRetailHead} onValueChange={setSelectedRetailHead}>
          <SelectTrigger className="w-[200px]" data-testid="retail-head-filter">
            <SelectValue placeholder="Filter by Retail Head" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Retail Heads</SelectItem>
            {retailHeads.map((head) => (
              <SelectItem key={head.id} value={head.id}>
                {head.name || head.email}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {/* PDF Export */}
      <PdfDownloadButton
        endpoint={`${apiPrefix || '/admin'}/export-task-summary-pdf?date=${dateMode === 'single' ? format(selectedDate, 'yyyy-MM-dd') : format(rangeFrom, 'yyyy-MM-dd')}`}
        filename={`ValuePlus_TaskSummary_${format(selectedDate, 'yyyy-MM-dd')}.pdf`}
        label="Download PDF"
        testId="task-summary-pdf-btn"
      />
    </div>
  );
};

export default TaskSummaryFilters;
