import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { RefreshCw, Download } from 'lucide-react';
import PdfDownloadButton from '@/components/shared/PdfDownloadButton';
import { DATE_PRESETS } from './constants';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const FilterBar = ({ dateFrom, dateTo, setDateFrom, setDateTo, brand, setBrand, storeId, setStoreId, brands, stores, onRefresh, apiPrefix, brandFilter }) => (
  <div className="flex flex-wrap gap-2 items-end" data-testid="attendance-filters">
    <div className="flex gap-1">
      {DATE_PRESETS.map(p => (
        <Button key={p.label} variant="outline" size="sm" className="text-xs h-8 px-2"
          onClick={() => { const [f, t] = p.getValue(); setDateFrom(f); setDateTo(t); }}
          data-testid={`preset-${p.label.toLowerCase().replace(' ', '-')}`}>
          {p.label}
        </Button>
      ))}
    </div>
    <Input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} className="w-[130px] h-8 text-xs" data-testid="filter-date-from" />
    <Input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)} className="w-[130px] h-8 text-xs" data-testid="filter-date-to" />
    <Select value={brand} onValueChange={setBrand}>
      <SelectTrigger className="w-[150px] h-8 text-xs" data-testid="filter-brand"><SelectValue placeholder="All Brands" /></SelectTrigger>
      <SelectContent><SelectItem value="all">All Brands</SelectItem>
        {brands.map(b => <SelectItem key={b} value={b}>{b}</SelectItem>)}</SelectContent>
    </Select>
    <Select value={storeId} onValueChange={setStoreId}>
      <SelectTrigger className="w-[150px] h-8 text-xs" data-testid="filter-store"><SelectValue placeholder="All Stores" /></SelectTrigger>
      <SelectContent><SelectItem value="all">All Stores</SelectItem>
        {stores.map(s => <SelectItem key={s.storeId} value={s.storeId}>{s.storeId}</SelectItem>)}</SelectContent>
    </Select>
    <Button variant="outline" size="sm" className="h-8" onClick={onRefresh} data-testid="refresh-btn"><RefreshCw className="w-3.5 h-3.5 mr-1" />Refresh</Button>
    <PdfDownloadButton
      endpoint={`${(apiPrefix || '/api/admin').replace('/api', '')}/export-attendance-pdf${brandFilter !== 'all' ? `?brand=${brandFilter}` : ''}`}
      filename={`Attendance_${dateFrom}_to_${dateTo}.pdf`} label="PDF" testId="attendance-pdf-btn" />
    <a href={`${API}${(apiPrefix || '/api/admin').replace('/api', '')}/attendance-export-excel?date_from=${dateFrom}&date_to=${dateTo}${brand !== 'all' ? `&brand=${brand}` : ''}${storeId !== 'all' ? `&store_id=${storeId}` : ''}`}
       target="_blank" rel="noreferrer">
      <Button variant="outline" size="sm" className="h-8" data-testid="export-excel-btn"><Download className="w-3.5 h-3.5 mr-1" />Excel</Button>
    </a>
  </div>
);

export default FilterBar;
