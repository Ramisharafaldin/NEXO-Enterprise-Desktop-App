import React, { useState, useEffect, useRef } from 'react';
import { 
  Database, 
  FileSpreadsheet, 
  Server, 
  HardDrive, 
  Globe, 
  Download, 
  UploadCloud, 
  CheckCircle2, 
  AlertCircle, 
  RefreshCw, 
  Layers, 
  Table, 
  ArrowRight,
  ArrowLeft,
  Key,
  Calendar,
  Clock,
  Check,
  ShieldCheck,
  FileCheck,
  Trash2
} from 'lucide-react';
import { translations, Language } from '../i18n/translations';
import { api, IngestionLog, ErpConnection, SqlServerTestResult, UploadProgressInfo } from '../api/client';
import { formatExportSuccessToast } from '../utils/exportDownload';

interface DataHubViewProps {
  projectId: string;
  projectName: string;
  dormantCount?: number;
  onRefreshProject: () => void;
  onErpStatusChange?: (connected: boolean) => void;
  language: Language;
}

type ActiveConnector = 'excel' | 'sql' | 'local_db' | 'api' | 'logs';

export const DataHubView: React.FC<DataHubViewProps> = ({
  projectId,
  projectName,
  dormantCount,
  onRefreshProject,
  onErpStatusChange,
  language,
}) => {
  const t = translations[language];
  const isAr = language === 'ar';
  const hubT = (t as any).dataHub || {};

  const templateColumns = {
    sales: isAr
      ? ['كود الصنف', 'الفرع / المخزن', 'تاريخ البيع', 'الكمية المباعة', 'قيمة المبيعات']
      : ['CODE', 'LOCA', 'SALE_DATE', 'QTY_SOLD', 'REVENUE'],
    inventory: isAr
      ? ['كود الصنف', 'اسم الصنف', 'القسم / المجموعة', 'الفرع / المخزن', 'الرصيد المتوفر', 'سعر التكلفة', 'المورد']
      : ['CODE', 'DESC', 'CATI', 'LOCA', 'ONHA', 'COST', 'SUPP'],
    inTransit: isAr
      ? ['كود الصنف', 'الفرع / المخزن', 'رقم أمر الشراء / الشحنة', 'الكمية في الطريق', 'تاريخ الوصول المتوقع', 'المورد', 'حالة الشحنة']
      : ['CODE', 'LOCA', 'PO_NUMBER', 'QTY_IN_TRANSIT', 'EXPECTED_DATE', 'SUPP', 'STATUS']
  };

  const [activeConnector, setActiveConnector] = useState<ActiveConnector>('excel');
  const [logs, setLogs] = useState<IngestionLog[]>([]);
  const [connections, setConnections] = useState<ErpConnection[]>([]);
  const [isLoadingLogs, setIsLoadingLogs] = useState(false);
  const [notification, setNotification] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Template download states
  const [downloadingTemplate, setDownloadingTemplate] = useState<string | null>(null);

  // 1. Excel / CSV Connector State
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [importType, setImportType] = useState<'combined' | 'inventory' | 'sales' | 'in_transit'>('combined');
  const [mergeMode, setMergeMode] = useState<'merge' | 'replace'>('merge');
  const [inspectData, setInspectData] = useState<{
    columns: string[];
    previewRows: any[];
    rowCount: number;
    suggestedMappings: Record<string, string>;
  } | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [isProcessingFile, setIsProcessingFile] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<UploadProgressInfo | null>(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const timerRef = useRef<any>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, []);

  // 2. SQL Server Connector State
  const [sqlHost, setSqlHost] = useState('');
  const [sqlPort, setSqlPort] = useState<number>(1433);
  const [sqlDb, setSqlDb] = useState('');
  const [sqlAuthMode, setSqlAuthMode] = useState<'sql' | 'windows'>('sql');
  const [sqlUser, setSqlUser] = useState('');
  const [sqlPass, setSqlPass] = useState('');
  const [sqlTrustCert, setSqlTrustCert] = useState(false);
  const [sqlItemsTable, setSqlItemsTable] = useState('');
  const [sqlSalesTable, setSqlSalesTable] = useState('');
  const [sqlCustomQuery, setSqlCustomQuery] = useState('');
  const [sqlUseCustomQuery, setSqlUseCustomQuery] = useState(false);
  const [sqlSaveProfile, setSqlSaveProfile] = useState(true);
  const [sqlProfileName, setSqlProfileName] = useState('');
  const [sqlTestState, setSqlTestState] = useState<'idle' | 'testing' | 'success' | 'error'>('idle');
  const [sqlTestResult, setSqlTestResult] = useState<SqlServerTestResult | null>(null);
  const [isSyncingSql, setIsSyncingSql] = useState(false);

  // 3. Local DB Connector State
  const localDbFileRef = useRef<HTMLInputElement>(null);
  const [localDbFile, setLocalDbFile] = useState<File | null>(null);
  const [inspectDbResult, setInspectDbResult] = useState<{
    file_type: 'duckdb' | 'sqlite';
    tables: string[];
    table_details: Record<string, { columns: { name: string; type: string }[]; preview: any[]; preview_rows?: any[]; row_count: number }>;
  } | null>(null);
  const [selectedDbTable, setSelectedDbTable] = useState('');
  const [dbUseCustomQuery, setDbUseCustomQuery] = useState(false);
  const [dbCustomQuery, setDbCustomQuery] = useState('');
  const [dbDataCategory, setDbDataCategory] = useState<'inventory' | 'sales'>('inventory');
  const [isInspectingDb, setIsInspectingDb] = useState(false);
  const [isImportingDb, setIsImportingDb] = useState(false);

  // 4. REST API / Web Feed State
  const [webFeedMode, setWebFeedMode] = useState<'google_sheets' | 'api_url'>('google_sheets');
  const [apiUrl, setApiUrl] = useState('');
  const [apiHeaderName, setApiHeaderName] = useState('');
  const [apiAuthToken, setApiAuthToken] = useState('');
  const [apiCategory, setApiCategory] = useState<'inventory' | 'sales'>('inventory');
  const [apiPreview, setApiPreview] = useState<{ columns: string[]; row_count: number; preview_rows: any[] } | null>(null);
  const [isPreviewingApi, setIsPreviewingApi] = useState(false);
  const [isImportingApi, setIsImportingApi] = useState(false);
  const [apiSaveProfile, setApiSaveProfile] = useState(false);
  const [apiProfileName, setApiProfileName] = useState('');

  // Saved Sources management state
  const [syncingConnId, setSyncingConnId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingConnId, setDeletingConnId] = useState<string | null>(null);

  const formatFileSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  // Load audit logs and saved profiles
  const loadLogsAndConnections = async () => {
    setIsLoadingLogs(true);
    try {
      const res = await api.getIngestionLogs(projectId);
      const loadedConns = res.connections || [];
      setLogs(res.logs || []);
      setConnections(loadedConns);
      onErpStatusChange?.(
        Boolean(loadedConns.some(c => c.source_type === 'sql_server' && c.last_sync_status === 'success'))
      );
    } catch (err) {
      console.warn('Could not load ingestion logs:', err);
    } finally {
      setIsLoadingLogs(false);
    }
  };

  useEffect(() => {
    loadLogsAndConnections();
  }, [projectId]);

  const showNotification = (type: 'success' | 'error', message: string) => {
    setNotification({ type, message });
    setTimeout(() => setNotification(null), 6000);
  };

  // Download template handler
  const handleDownloadTemplate = async (templateType: 'sales' | 'inventory' | 'in-transit') => {
    setDownloadingTemplate(templateType);
    try {
      const result = await api.downloadTemplate(templateType, undefined, language);
      const toastText = formatExportSuccessToast(result, isAr);
      if (toastText) {
        showNotification('success', toastText);
      }
    } catch (err: any) {
      showNotification('error', err.message || 'Failed to download template');
    } finally {
      setDownloadingTemplate(null);
    }
  };

  // Bilingual column map for client-side auto-mapping fallback
  const BILINGUAL_COL_MAP: Record<string, string[]> = {
    code: ['code', 'sku', 'item_code', 'itemcode', 'item', 'كود الصنف', 'كود', 'رمز الصنف', 'رقم الصنف'],
    description: ['desc', 'description', 'item_description', 'name', 'item_name', 'اسم الصنف', 'الوصف', 'بيان الصنف'],
    category: ['category', 'cat', 'cati', 'family', 'group', 'product_line', 'القسم / المجموعة', 'التصنيف', 'الفئة', 'المجموعة', 'القسم'],
    location: ['loc', 'location', 'loca', 'warehouse', 'wh', 'branch', 'site', 'الفرع / المخزن', 'المستودع', 'المخزن', 'الفرع', 'الموقع'],
    on_hand: ['on_hand', 'onhand', 'onha', 'stock', 'balance', 'qty_on_hand', 'inventory', 'الرصيد المتوفر', 'الرصيد', 'الرصيد الحالي', 'المخزون الحالي', 'المتوفر'],
    on_order: ['on_order', 'onorder', 'onow', 'onor', 'in_transit', 'po_qty', 'قيد التوريد', 'تحت الطلب', 'في الطريق', 'أوامر مفتوحة'],
    lead_time_days: ['lead_time', 'leadtime', 'lt', 'ltim', 'lead_time_days', 'مهلة التوريد (يوم)', 'مهلة التوريد', 'فترة التوريد (يوم)', 'فترة التوريد'],
    lead_time_variance_days: ['lt_var', 'ltiv', 'lead_time_variance', 'تذبذب التوريد', 'تباين التوريد', 'انحراف التوريد'],
    service_level: ['service_level', 'servicelevel', 'sl', 'slev', 'مستوى الخدمة %', 'مستوى الخدمة', 'نسبة الخدمة'],
    min_batch: ['min_batch', 'moq', 'minb', 'min_order', 'الحد الأدنى للطلب', 'أدنى كمية', 'أقل كمية للطلب'],
    batch_rounding: ['batch_rounding', 'rounding', 'brou', 'box_qty', 'مضاعفات العبوة', 'مضاعفات الطلب', 'الكرتونة', 'حجم الصندوق'],
    purchase_price: ['cost', 'purchase_price', 'unit_cost', 'purchase_cost', 'سعر التكلفة', 'التكلفة', 'سعر الشراء'],
    sales_price: ['price', 'sales_price', 'retail', 'selling_price', 'pric', 'سعر البيع', 'السعر'],
    supplier: ['supplier', 'supp', 'vendor', 'المورد', 'اسم المورد'],
    period: [
      'sale_date', 'date', 'transaction_date', 'period', 'period_date', 'month', 'invoice_date', 'saledate',
      'تاريخ البيع', 'التاريخ', 'تاريخ الفاتورة', 'الفترة / الشهر', 'الفترة', 'الشهر', 'تاريخ الحركة', 'تاريخ العملية'
    ],
    qty_sold: ['qty_sold', 'actual', 'sales_qty', 'quantity_sold', 'units_sold', 'الكمية المباعة', 'المبيعات', 'الكمية'],
    revenue: ['revenue', 'sales_value', 'amount', 'total_sales', 'قيمة المبيعات', 'الإيراد', 'المبلغ'],
    order_no: ['order_no', 'order', 'po_number', 'po', 'order_id', 'order_num', 'رقم أمر الشراء / الشحنة', 'رقم أمر الشراء', 'رقم الطلب', 'رقم الشحنة', 'رقم الأمر'],
    destination: ['destination', 'dest', 'target_wh', 'to_location', 'الفرع / المخزن', 'المستودع المستلم', 'الوجهة', 'الموقع', 'إلى'],
    eta_date: ['eta_date', 'eta', 'arrival_date', 'delivery_date', 'expected_date', 'تاريخ الوصول المتوقع', 'تاريخ الوصول', 'تاريخ الاستلام'],
    carrier: ['carrier', 'shipping_line', 'forwarder', 'transport', 'الناقل', 'شركة الشحن', 'الخط الملاحي'],
    status: ['status', 'shipment_status', 'حالة الشحنة', 'الحالة'],
    quantity: ['quantity', 'qty', 'units', 'shipped_qty', 'qty_in_transit', 'الكمية في الطريق', 'الكمية', 'العدد', 'عدد الوحدات']
  };

  // 1. File Upload & Inspection
  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSelectedFile(file);
    setIsProcessingFile(true);
    setUploadProgress({
      percent: 5,
      stage_ar: 'جاري فحص وتجهيز الملف...',
      stage_en: 'Inspecting file structure...',
      status: 'uploading'
    });
    const startTime = Date.now();
    setElapsedSeconds(0);
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = setInterval(() => {
      setElapsedSeconds((Date.now() - startTime) / 1000);
    }, 100);

    try {
      const insp = await api.inspectFile(file, (info) => {
        setUploadProgress(info);
      });
      const cols = insp.columns || [];
      const mergedMapping: Record<string, string> = { ...(insp.suggested_mappings || {}) };

      // Ensure 100% round-trip recognition client-side
      for (const [field, candidates] of Object.entries(BILINGUAL_COL_MAP)) {
        if (!mergedMapping[field]) {
          const match = cols.find(c => {
            const cl = c.trim().toLowerCase();
            return candidates.some(cand => cl === cand.toLowerCase() || cl.includes(cand.toLowerCase()) || cand.toLowerCase().includes(cl));
          });
          if (match) {
            mergedMapping[field] = match;
          }
        }
      }

      // Auto-detect importType if matching specialized template columns
      if (cols.some(c => ['حالة الشحنة', 'STATUS', 'EXPECTED_DATE', 'تاريخ الوصول المتوقع'].includes(c.trim()))) {
        setImportType('in_transit');
      } else if (cols.some(c => ['تاريخ البيع', 'SALE_DATE', 'الفترة / الشهر', 'PERIOD', 'QTY_SOLD', 'الكمية المباعة'].includes(c.trim()))) {
        setImportType('sales');
      } else if (cols.some(c => ['الرصيد المتوفر', 'ONHA', 'مهلة التوريد (يوم)', 'LTIM'].includes(c.trim()))) {
        setImportType('inventory');
      }

      setInspectData({
        columns: insp.columns,
        previewRows: insp.preview_rows,
        rowCount: insp.row_count,
        suggestedMappings: mergedMapping
      });
      setColumnMapping(mergedMapping);
    } catch (err: any) {
      showNotification('error', err.message || 'Failed to inspect file structure');
    } finally {
      setIsProcessingFile(false);
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      setTimeout(() => {
        setUploadProgress(null);
      }, 1200);
    }
  };

  const handleCommitTypedImport = async () => {
    if (!selectedFile || isProcessingFile) return;
    setIsProcessingFile(true);
    setUploadProgress({
      percent: 5,
      stage_ar: 'بدء نقل البيانات إلى محرك DuckDB...',
      stage_en: 'Starting data transfer to DuckDB engine...',
      status: 'uploading'
    });
    const startTime = Date.now();
    setElapsedSeconds(0);
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = setInterval(() => {
      setElapsedSeconds((Date.now() - startTime) / 1000);
    }, 100);

    try {
      const res = await api.importTypedFile(
        selectedFile,
        importType,
        projectId,
        undefined,
        mergeMode,
        columnMapping,
        (info) => {
          setUploadProgress(info);
        }
      );
      const formattedRows = (res.rows_processed || 0).toLocaleString();
      const elapsedStr = res.elapsed_seconds != null ? ` في ${res.elapsed_seconds.toFixed(2)} ثانية` : '';
      const elapsedStrEn = res.elapsed_seconds != null ? ` in ${res.elapsed_seconds.toFixed(2)}s` : '';
      showNotification('success', isAr 
        ? `تم استيراد ${formattedRows} سجل مباشرة إلى DuckDB${elapsedStr} بنجاح!` 
        : `Successfully ingested ${formattedRows} rows directly into DuckDB${elapsedStrEn}!`
      );
      setSelectedFile(null);
      setInspectData(null);
      onRefreshProject();
      loadLogsAndConnections();
    } catch (err: any) {
      showNotification('error', err.message || 'Import failed');
    } finally {
      setIsProcessingFile(false);
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      setTimeout(() => {
        setUploadProgress(null);
      }, 1500);
    }
  };

  // 2. SQL Server Test & Import
  const handleTestSqlServer = async () => {
    setSqlTestState('testing');
    setSqlTestResult(null);
    try {
      const res = await api.testSqlServer({
        server_host: sqlHost,
        database_name: sqlDb,
        port: sqlPort,
        auth_mode: sqlAuthMode,
        username: sqlUser,
        password: sqlPass,
        trust_server_certificate: sqlTrustCert,
        simulate_demo: false
      });
      setSqlTestResult(res);
      setSqlTestState(res.success ? 'success' : 'error');
    } catch (err: any) {
      setSqlTestState('error');
      setSqlTestResult({
        success: false,
        error: err.message || 'Connection failed'
      });
    }
  };

  const handleImportSqlServer = async () => {
    setIsSyncingSql(true);
    try {
      const res = await api.importSqlServer({
        server_host: sqlHost,
        database_name: sqlDb,
        port: sqlPort,
        auth_mode: sqlAuthMode,
        username: sqlUser,
        password: sqlPass,
        trust_server_certificate: sqlTrustCert,
        items_table: sqlItemsTable.trim() || undefined,
        sales_table: sqlSalesTable.trim() || undefined,
        custom_sql: sqlUseCustomQuery && sqlCustomQuery ? sqlCustomQuery : undefined,
        project_id: projectId,
        save_profile: sqlSaveProfile,
        profile_name: sqlProfileName.trim() || undefined,
        merge_mode: mergeMode,
        simulate_demo: false
      });
      showNotification('success', isAr
        ? `تم سحب ${res.imported_skus} صنف من خادم SQL Server ومزامنتها بنجاح!`
        : `Successfully imported ${res.imported_skus} items from Microsoft SQL Server!`
      );
      onRefreshProject();
      loadLogsAndConnections();
    } catch (err: any) {
      showNotification('error', err.message || 'SQL Server sync failed');
    } finally {
      setIsSyncingSql(false);
    }
  };

  // 3. Local DB Inspect & Import
  const handleInspectLocalDb = async () => {
    if (!localDbFile) return;
    setIsInspectingDb(true);
    setInspectDbResult(null);
    try {
      const res = await api.inspectLocalDb(localDbFile);
      setInspectDbResult(res);
      if (res.tables && res.tables.length > 0) {
        setSelectedDbTable(res.tables[0]);
      }
    } catch (err: any) {
      showNotification('error', err.message || 'Failed to inspect database');
    } finally {
      setIsInspectingDb(false);
    }
  };

  const handleImportLocalDb = async () => {
    if (!localDbFile) return;
    const activeCustomQuery = dbUseCustomQuery ? dbCustomQuery.trim() : '';
    if (!selectedDbTable && !activeCustomQuery) return;
    setIsImportingDb(true);
    try {
      const res = await api.importLocalDb({
        file: localDbFile,
        tableName: selectedDbTable || '',
        customQuery: activeCustomQuery || undefined,
        dataCategory: dbDataCategory,
        projectId: projectId,
        mergeMode: mergeMode
      });
      showNotification('success', isAr
        ? `تم استيراد ${res.rows_processed} سجل من قاعدة البيانات المحلية بنجاح!`
        : `Successfully imported ${res.rows_processed} rows from local database!`
      );
      onRefreshProject();
      loadLogsAndConnections();
    } catch (err: any) {
      showNotification('error', err.message || 'Local DB import failed');
      loadLogsAndConnections();
    } finally {
      setIsImportingDb(false);
    }
  };

  // 4. REST API / Google Sheets Preview & Import
  const handlePreviewApi = async () => {
    if (!apiUrl.trim()) return;
    setIsPreviewingApi(true);
    setApiPreview(null);
    try {
      const isSheets = webFeedMode === 'google_sheets';
      const res = await api.previewExternalUrl(
        apiUrl.trim(),
        isSheets ? undefined : (apiHeaderName.trim() || undefined),
        isSheets ? undefined : (apiAuthToken.trim() || undefined)
      );
      setApiPreview(res);
    } catch (err: any) {
      showNotification('error', err.message || 'Failed to fetch remote feed');
    } finally {
      setIsPreviewingApi(false);
    }
  };

  const handleImportApi = async () => {
    if (!apiUrl.trim()) return;
    setIsImportingApi(true);
    try {
      const isSheets = webFeedMode === 'google_sheets';
      const res = await api.importExternalUrl({
        url: apiUrl.trim(),
        sourceMode: webFeedMode,
        authHeader: isSheets ? undefined : (apiHeaderName.trim() || undefined),
        authToken: isSheets ? undefined : (apiAuthToken.trim() || undefined),
        dataCategory: apiCategory,
        projectId: projectId,
        mergeMode: mergeMode,
        saveProfile: apiSaveProfile,
        profileName: apiProfileName.trim() || (isSheets ? 'Google Sheets Feed' : 'REST API Feed')
      });
      showNotification('success', isAr
        ? `تم سحب ${res.rows_processed} سجل من الرابط وحفظها في قاعدة البيانات!`
        : `Successfully ingested ${res.rows_processed} records from remote feed!`
      );
      onRefreshProject();
      loadLogsAndConnections();
    } catch (err: any) {
      showNotification('error', err.message || 'Web feed import failed');
    } finally {
      setIsImportingApi(false);
    }
  };

  // 5. Saved Project Sources Actions
  const handleSyncConnection = async (conn: ErpConnection) => {
    setSyncingConnId(conn.id);
    try {
      const res = await api.syncSavedSource(projectId, conn.id);
      const countVal = res.imported_skus ?? res.rows_processed ?? 0;
      showNotification('success', isAr
        ? `تمت المزامنة بنجاح من ${res.profile_name} (${countVal} سجل)!`
        : `Successfully re-synced ${countVal} records from ${res.profile_name}!`
      );
      onRefreshProject();
      loadLogsAndConnections();
    } catch (err: any) {
      showNotification('error', err.message || 'Quick sync failed');
      loadLogsAndConnections();
    } finally {
      setSyncingConnId(null);
    }
  };

  const handleDeleteConnection = async (conn: ErpConnection) => {
    if (confirmDeleteId !== conn.id) {
      setConfirmDeleteId(conn.id);
      return;
    }
    setDeletingConnId(conn.id);
    try {
      await api.deleteConnection(projectId, conn.id);
      setConfirmDeleteId(null);
      showNotification('success', isAr
        ? `تم حذف ملف الاتصال "${conn.name}" بنجاح.`
        : `Deleted saved profile "${conn.name}".`
      );
      await loadLogsAndConnections();
      if (conn.source_type === 'sql_server') {
        onRefreshProject();
      }
    } catch (err: any) {
      showNotification('error', err.message || 'Failed to delete saved connection');
    } finally {
      setDeletingConnId(null);
    }
  };

  return (
    <div className="flex-1 flex flex-col h-full bg-[#F3F4F6] text-[#1E293B] overflow-y-auto select-none" dir={isAr ? 'rtl' : 'ltr'}>
      {/* Toast Notification */}
      {notification && (
        <div className={`fixed top-4 ${isAr ? 'left-6' : 'right-6'} z-50 flex items-center gap-2.5 px-4 py-3 rounded-lg shadow-lg border text-xs font-semibold animate-in fade-in slide-in-from-top-3 ${
          notification.type === 'success'
            ? 'bg-emerald-50 border-emerald-300 text-emerald-800'
            : 'bg-rose-50 border-rose-300 text-rose-800'
        }`}>
          {notification.type === 'success' ? <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" /> : <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />}
          <span>{notification.message}</span>
        </div>
      )}

      {/* Main Header Strip */}
      <div className="bg-[#343D46] text-white px-6 py-4 flex-none border-b border-[#2A3138] flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-[#2196F3] rounded-lg shadow-sm">
            <Database className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight text-white flex items-center gap-2">
              <span>{hubT.title || (isAr ? 'مركز تغذية واستيراد البيانات' : 'Data Hub & Ingestion Engine')}</span>
              <span className="text-[11px] font-normal px-2 py-0.5 rounded bg-slate-700/80 text-slate-300 border border-slate-600">
                {projectName}
              </span>
            </h1>
            <p className="text-[12px] text-slate-300 mt-0.5">
              {hubT.subtitle || (isAr ? 'تغذية مؤسسية موحدة: نماذج إكسل، الربط المباشر مع SQL Server، وقواعد DuckDB و SQLite' : 'Unified enterprise ingestion: Excel templates, Microsoft SQL Server ERP, DuckDB/SQLite, and REST APIs')}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Informational Audit Pill for Dormant SKUs Excluded */}
          {dormantCount !== undefined && dormantCount > 0 && (
            <div className="flex items-center gap-2 px-3 py-1.5 bg-amber-500/15 border border-amber-400/40 text-amber-200 rounded-md text-xs font-medium shadow-xs">
              <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse shrink-0" />
              <span>
                {isAr
                  ? `تم استبعاد ${dormantCount.toLocaleString()} صنف رصيده صفر وبدون مبيعات من التحليل`
                  : `${dormantCount.toLocaleString()} dormant SKUs (zero stock & zero sales) excluded from analysis`}
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Primary Connector Tabs Navigation */}
      <div className="bg-white border-b border-[#D1D5DB] px-6 flex items-center gap-2 text-xs font-medium">
        <button
          onClick={() => setActiveConnector('excel')}
          className={`flex items-center gap-2 py-3 px-3.5 border-b-2 transition cursor-pointer ${
            activeConnector === 'excel'
              ? 'border-[#2196F3] text-[#2196F3] font-bold'
              : 'border-transparent text-slate-600 hover:text-slate-900'
          }`}
        >
          <FileSpreadsheet className="w-4 h-4 text-emerald-600" />
          <span>{hubT.excelTab || (isAr ? 'ملفات إكسيل و CSV' : 'Excel & CSV Files')}</span>
        </button>

        <button
          onClick={() => setActiveConnector('sql')}
          className={`flex items-center gap-2 py-3 px-3.5 border-b-2 transition cursor-pointer ${
            activeConnector === 'sql'
              ? 'border-[#2196F3] text-[#2196F3] font-bold'
              : 'border-transparent text-slate-600 hover:text-slate-900'
          }`}
        >
          <Server className="w-4 h-4 text-[#2196F3]" />
          <span>{hubT.sqlServerTab || (isAr ? 'خادم SQL Server ERP' : 'SQL Server ERP')}</span>
        </button>

        <button
          onClick={() => setActiveConnector('local_db')}
          className={`flex items-center gap-2 py-3 px-3.5 border-b-2 transition cursor-pointer ${
            activeConnector === 'local_db'
              ? 'border-[#2196F3] text-[#2196F3] font-bold'
              : 'border-transparent text-slate-600 hover:text-slate-900'
          }`}
        >
          <HardDrive className="w-4 h-4 text-amber-600" />
          <span>{hubT.localDbTab || (isAr ? 'قواعد DuckDB / SQLite' : 'DuckDB & SQLite')}</span>
        </button>

        <button
          onClick={() => setActiveConnector('api')}
          className={`flex items-center gap-2 py-3 px-3.5 border-b-2 transition cursor-pointer ${
            activeConnector === 'api'
              ? 'border-[#2196F3] text-[#2196F3] font-bold'
              : 'border-transparent text-slate-600 hover:text-slate-900'
          }`}
        >
          <Globe className="w-4 h-4 text-indigo-600" />
          <span>{hubT.apiTab || (isAr ? 'روابط API و Google Sheets' : 'REST API & Web Feeds')}</span>
        </button>

        <button
          onClick={() => setActiveConnector('logs')}
          className={`flex items-center gap-2 py-3 px-3.5 border-b-2 transition cursor-pointer ${
            activeConnector === 'logs'
              ? 'border-[#2196F3] text-[#2196F3] font-bold'
              : 'border-transparent text-slate-600 hover:text-slate-900'
          }`}
        >
          <Clock className="w-4 h-4 text-slate-500" />
          <span>{hubT.auditTab || (isAr ? 'سجل العمليات (Audit Log)' : 'Ingestion Audit Log')}</span>
          {logs.length > 0 && (
            <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-slate-100 text-slate-700 font-bold border border-slate-300">
              {logs.length}
            </span>
          )}
        </button>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 p-6 space-y-6 max-w-7xl mx-auto w-full">
        {/* Saved Project Sources Card */}
        {connections.length > 0 && (
          <div className="bg-white rounded-lg border border-[#D1D5DB] p-4 shadow-xs space-y-3">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-[#2196F3]" />
                <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wide">
                  {hubT.savedSourcesTitle || (isAr ? 'المصادر المحفوظة للمشروع' : 'Saved Project Sources')}
                </h3>
                <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                  {connections.length}
                </span>
              </div>
              <span className="text-[11px] text-slate-400">
                {isAr ? 'بيانات الاعتماد مشفرة محلياً عبر DPAPI' : 'Credentials encrypted locally via Windows DPAPI'}
              </span>
            </div>

            <div className="divide-y divide-slate-100">
              {connections.map((conn) => {
                const srcType = conn.source_type || 'sql_server';
                const badgeLabel =
                  srcType === 'sql_server'
                    ? 'SQL Server'
                    : srcType === 'google_sheets'
                    ? 'Google Sheets'
                    : 'REST API';
                const badgeStyle =
                  srcType === 'sql_server'
                    ? 'bg-blue-50 text-blue-700 border-blue-200'
                    : srcType === 'google_sheets'
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-indigo-50 text-indigo-700 border-indigo-200';
                const targetSummary =
                  srcType === 'sql_server'
                    ? `${conn.server_host || ''}${conn.database_name ? ` / ${conn.database_name}` : ''}`
                    : (conn.api_url || '');
                const truncatedTarget =
                  targetSummary.length > 60 ? `${targetSummary.slice(0, 57)}...` : targetSummary;

                return (
                  <div
                    key={conn.id}
                    className="py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`px-2 py-0.5 rounded border text-[10px] font-bold ${badgeStyle}`}>
                          {badgeLabel}
                        </span>
                        <span className="text-xs font-bold text-slate-800 truncate">{conn.name}</span>
                        {conn.data_category && (
                          <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-medium">
                            {conn.data_category}
                          </span>
                        )}
                        {conn.merge_mode && (
                          <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-medium">
                            {conn.merge_mode}
                          </span>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                        {truncatedTarget && <span className="font-mono truncate max-w-md" dir="ltr">{truncatedTarget}</span>}
                        {(conn.last_synced_at || conn.last_sync_time) && (
                          <span className="text-slate-400">
                            {isAr ? 'آخر مزامنة:' : 'Last sync:'}{' '}
                            {new Date(conn.last_synced_at || conn.last_sync_time || '').toLocaleString(
                              language === 'ar' ? 'ar-EG' : 'en-US'
                            )}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => handleSyncConnection(conn)}
                        disabled={syncingConnId === conn.id || deletingConnId === conn.id}
                        className="flex items-center gap-1.5 px-3 py-1.5 bg-[#2196F3] hover:bg-blue-600 text-white rounded text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                      >
                        <RefreshCw className={`w-3.5 h-3.5 ${syncingConnId === conn.id ? 'animate-spin' : ''}`} />
                        <span>{hubT.syncNow || (isAr ? 'مزامنة الآن' : 'Sync Now')}</span>
                      </button>

                      {confirmDeleteId === conn.id ? (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => handleDeleteConnection(conn)}
                            disabled={deletingConnId === conn.id}
                            className="px-2.5 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded text-xs font-bold transition cursor-pointer disabled:opacity-50"
                          >
                            {hubT.confirmDeleteSource || (isAr ? 'تأكيد الحذف؟' : 'Confirm?')}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="px-2 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded text-xs font-medium cursor-pointer"
                          >
                            {isAr ? 'إلغاء' : 'Cancel'}
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(conn.id)}
                          disabled={syncingConnId === conn.id || deletingConnId === conn.id}
                          className="flex items-center gap-1 px-2.5 py-1.5 bg-white hover:bg-rose-50 text-rose-600 border border-rose-200 rounded text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                          title={hubT.deleteSource || (isAr ? 'حذف' : 'Delete')}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          <span>{hubT.deleteSource || (isAr ? 'حذف' : 'Delete')}</span>
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 1: EXCEL & CSV CONNECTOR                                              */}
        {/* ========================================================================= */}
        {activeConnector === 'excel' && (
          <div className="space-y-6">
            {/* Template Download Hero Banner */}
            <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800 uppercase tracking-wide">
                      {isAr ? 'نماذج جاهزة' : 'Official Templates'}
                    </span>
                    <h3 className="text-sm font-bold text-slate-800">
                      {isAr ? 'تصدير نماذج إكسل القياسية الفارغة مع أمثلة عملية' : 'Standard Blank Excel Templates with Realistic Examples'}
                    </h3>
                  </div>
                  <p className="text-xs text-slate-500 max-w-2xl">
                    {hubT.templateBannerDesc || (isAr ? 'قم بتحميل النماذج القياسية الجاهزة المنسقة مع أمثلة عملية لاستيراد بياناتك فوراً وبشكل آلي 100% عبر الحوار الأصلي للويندوز.' : 'Download pre-formatted Excel templates with styled headers and realistic sample rows for instant automated import using native Windows Save As dialog.')}
                  </p>
                </div>
                <div className="text-[11px] font-medium text-slate-400 bg-slate-50 px-2.5 py-1 rounded border border-slate-200 self-start md:self-auto">
                  {isAr ? 'تخطيط Excel متوافق مع اللغة الحالية (RTL)' : 'Language-aware Excel layout (LTR)'}
                </div>
              </div>

              {/* 3 Template Cards with Localized Column Preview Pills */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
                {/* Sales Template Card */}
                <div className="border border-emerald-200/80 bg-emerald-50/30 rounded-lg p-3.5 flex flex-col justify-between gap-3 hover:border-emerald-300 transition shadow-2xs">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-xs font-bold text-emerald-900 flex items-center gap-1.5">
                        <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
                        {isAr ? 'نموذج المبيعات' : 'Sales Template'}
                      </span>
                      <span className="text-[10px] font-semibold text-emerald-700 bg-emerald-100/80 px-1.5 py-0.5 rounded">
                        {templateColumns.sales.length} {isAr ? 'أعمدة' : 'cols'}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500 mb-2.5">
                      {isAr
                        ? 'حركات المبيعات اليومية أو الشهرية — يدعم النظام تكرار الصنف في نفس اليوم ويقوم بالجمع التلقائي'
                        : 'Daily or monthly sales transactions — repeated same-day SKU sales are summed automatically'}
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {templateColumns.sales.map((col, idx) => (
                        <span key={idx} className="px-1.5 py-0.5 bg-white border border-emerald-200 text-emerald-800 text-[10px] font-medium rounded">
                          {col}
                        </span>
                      ))}
                    </div>
                  </div>
                  <button
                    onClick={() => handleDownloadTemplate('sales')}
                    disabled={downloadingTemplate === 'sales'}
                    className="flex items-center justify-center gap-2 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded text-xs font-semibold transition cursor-pointer shadow-xs disabled:opacity-50 mt-1"
                  >
                    <Download className={`w-3.5 h-3.5 ${downloadingTemplate === 'sales' ? 'animate-bounce' : ''}`} />
                    <span>{hubT.downloadSalesTemplate || (isAr ? 'تحميل نموذج المبيعات (.xlsx)' : 'Download Sales Template (.xlsx)')}</span>
                  </button>
                </div>

                {/* Inventory Template Card */}
                <div className="border border-blue-200/80 bg-blue-50/30 rounded-lg p-3.5 flex flex-col justify-between gap-3 hover:border-blue-300 transition shadow-2xs">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-xs font-bold text-blue-900 flex items-center gap-1.5">
                        <span className="w-2 h-2 rounded-full bg-[#2196F3]"></span>
                        {isAr ? 'نموذج المخزون الميسر' : 'Lean Inventory Master'}
                      </span>
                      <span className="text-[10px] font-semibold text-blue-700 bg-blue-100/80 px-1.5 py-0.5 rounded">
                        {templateColumns.inventory.length} {isAr ? 'أعمدة أساسية' : 'essential cols'}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500 mb-2">
                      {isAr ? 'الأعمدة الـ 7 التشغيلية الأساسية فقط المستخرجة عادة من ERP أو نظام المستودعات' : 'The 7 core operational columns typically exported from warehouse or ERP systems'}
                    </p>
                    <div className="flex flex-wrap gap-1 mb-2.5">
                      {templateColumns.inventory.map((col, idx) => (
                        <span key={idx} className="px-1.5 py-0.5 bg-white border border-blue-200 text-blue-800 text-[10px] font-medium rounded">
                          {col}
                        </span>
                      ))}
                    </div>
                    <div className="p-2 bg-blue-50/90 rounded border border-blue-200/70 text-[10px] text-blue-900 leading-tight">
                      <span className="font-bold">{isAr ? '⚡ اشتقاق آلي ذكي:' : '⚡ Auto-Derived:'}</span>{' '}
                      {isAr 
                        ? 'مهل التوريد ومستوى الخدمة تُسحب من الإعدادات، والبضاعة بالطريق من الشحنات، وسعر البيع من المبيعات.'
                        : 'Lead times & Service Level pull from Settings, On-Order from In-Transit, and Price from Sales.'}
                    </div>
                  </div>
                  <button
                    onClick={() => handleDownloadTemplate('inventory')}
                    disabled={downloadingTemplate === 'inventory'}
                    className="flex items-center justify-center gap-2 px-3 py-1.5 bg-[#2196F3] hover:bg-blue-600 text-white rounded text-xs font-semibold transition cursor-pointer shadow-xs disabled:opacity-50 mt-1"
                  >
                    <Download className={`w-3.5 h-3.5 ${downloadingTemplate === 'inventory' ? 'animate-bounce' : ''}`} />
                    <span>{hubT.downloadInventoryTemplate || (isAr ? 'تحميل نموذج المخزون (7 أعمدة)' : 'Download Inventory Template (7 cols)')}</span>
                  </button>
                </div>

                {/* In-Transit Template Card */}
                <div className="border border-amber-200/80 bg-amber-50/30 rounded-lg p-3.5 flex flex-col justify-between gap-3 hover:border-amber-300 transition shadow-2xs">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-xs font-bold text-amber-900 flex items-center gap-1.5">
                        <span className="w-2 h-2 rounded-full bg-amber-500"></span>
                        {isAr ? 'نموذج الشحنات بالطريق' : 'In-Transit Shipments'}
                      </span>
                      <span className="text-[10px] font-semibold text-amber-700 bg-amber-100/80 px-1.5 py-0.5 rounded">
                        {templateColumns.inTransit.length} {isAr ? 'أعمدة' : 'cols'}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500 mb-2.5">
                      {isAr ? 'أوامر الشراء المفتوحة ومواعيد الوصول وحالات التخليص' : 'Open purchase orders, delivery ETAs & transit status'}
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {templateColumns.inTransit.map((col, idx) => (
                        <span key={idx} className="px-1.5 py-0.5 bg-white border border-amber-200 text-amber-800 text-[10px] font-medium rounded">
                          {col}
                        </span>
                      ))}
                    </div>
                  </div>
                  <button
                    onClick={() => handleDownloadTemplate('in-transit')}
                    disabled={downloadingTemplate === 'in-transit'}
                    className="flex items-center justify-center gap-2 px-3 py-1.5 bg-amber-600 hover:bg-amber-700 text-white rounded text-xs font-semibold transition cursor-pointer shadow-xs disabled:opacity-50 mt-1"
                  >
                    <Download className={`w-3.5 h-3.5 ${downloadingTemplate === 'in-transit' ? 'animate-bounce' : ''}`} />
                    <span>{isAr ? 'تحميل نموذج الشحن (.xlsx)' : 'Download In-Transit Template (.xlsx)'}</span>
                  </button>
                </div>
              </div>
            </div>

            {/* Ingestion Parameters Card */}
            <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
              <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                {isAr ? '1. إعدادات استيراد ودمج الملف' : '1. File Ingestion & Merge Parameters'}
              </h3>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Import Type */}
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    {hubT.importType || (isAr ? 'نوع البيانات المستوردة' : 'Data Category')}
                  </label>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {[
                      { id: 'combined', label: isAr ? 'ملف شامل' : 'Combined', desc: 'SKUs + History' },
                      { id: 'inventory', label: isAr ? 'سجل المخزون' : 'Inventory', desc: 'SKU Master' },
                      { id: 'sales', label: isAr ? 'حركات المبيعات' : 'Sales History', desc: 'Periodic Actuals' },
                      { id: 'in_transit', label: isAr ? 'شحنات بالطريق' : 'In-Transit', desc: 'Orders & ETAs' }
                    ].map(opt => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setImportType(opt.id as any)}
                        className={`p-2 rounded border text-left text-xs transition cursor-pointer ${
                          importType === opt.id
                            ? 'bg-blue-50 border-[#2196F3] text-blue-900 font-bold'
                            : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                        }`}
                      >
                        <div className="font-semibold">{opt.label}</div>
                        <div className="text-[10px] text-slate-400 font-normal">{opt.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Merge Mode */}
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    {hubT.mergeMode || (isAr ? 'أسلوب التحديث والدمج' : 'Ingestion Mode')}
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => setMergeMode('merge')}
                      className={`p-2 rounded border text-left text-xs transition cursor-pointer ${
                        mergeMode === 'merge'
                          ? 'bg-emerald-50 border-emerald-500 text-emerald-900 font-bold'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      <div className="font-semibold">{hubT.mergeOption || (isAr ? 'دمج وتحديث الحالي' : 'Merge & Update Existing')}</div>
                      <div className="text-[10px] text-slate-500 font-normal">
                        {isAr ? 'تحديث الأصناف المطابقة وإضافة الجديدة' : 'Upsert matching SKUs and append new'}
                      </div>
                    </button>

                    <button
                      type="button"
                      onClick={() => setMergeMode('replace')}
                      className={`p-2 rounded border text-left text-xs transition cursor-pointer ${
                        mergeMode === 'replace'
                          ? 'bg-amber-50 border-amber-500 text-amber-900 font-bold'
                          : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      <div className="font-semibold">{hubT.replaceOption || (isAr ? 'استبدال كامل البيانات' : 'Replace All Data')}</div>
                      <div className="text-[10px] text-slate-500 font-normal">
                        {isAr ? 'حذف أصناف المشروع الحالية وإحلال الجديدة' : 'Clear existing project SKUs and rewrite'}
                      </div>
                    </button>
                  </div>
                </div>
              </div>

              {mergeMode === 'replace' && (
                <div className="p-2.5 rounded bg-amber-50 border border-amber-200 text-amber-800 text-[11px] flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
                  <span>{hubT.confirmReplaceWarning || (isAr ? 'تنبيه: أسلوب الاستبدال سيقوم بحذف الأصناف الحالية في هذا المشروع واستبدالها بالبيانات الجديدة.' : 'Notice: Replace mode will overwrite existing SKU records in this project.')}</span>
                </div>
              )}
            </div>

            {/* Drag & Drop File Zone */}
            <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                  {isAr ? '2. اختيار أو سحب الملف' : '2. File Upload Dropzone'}
                </h3>
                {uploadProgress && (
                  <span className="text-xs font-bold font-mono text-cyan-600 flex items-center gap-1.5">
                    <span className="relative flex h-2 w-2">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-cyan-500"></span>
                    </span>
                    {uploadProgress.percent}%
                  </span>
                )}
              </div>

              {/* Live Upload & DuckDB Ingestion Progress Card */}
              {uploadProgress && (
                <div className="bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 border border-slate-700/80 rounded-xl p-4.5 shadow-xl text-white space-y-3.5 transition-all duration-300">
                  {/* Top Bar: Live Engine Status & Tabular Percentage */}
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2.5">
                      <span className="relative flex h-3 w-3">
                        {uploadProgress.status !== 'done' && uploadProgress.status !== 'error' && (
                          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75"></span>
                        )}
                        <span className={`relative inline-flex rounded-full h-3 w-3 ${
                          uploadProgress.status === 'done'
                            ? 'bg-emerald-400'
                            : uploadProgress.status === 'error'
                              ? 'bg-rose-500'
                              : 'bg-cyan-400'
                        }`}></span>
                      </span>

                      <div>
                        <div className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center gap-1.5">
                          <span>{isAr ? 'محرك المعالجة المباشر DuckDB' : 'Live DuckDB Ingestion Engine'}</span>
                          <span className="px-1.5 py-0.2 bg-cyan-950/80 border border-cyan-700/60 rounded text-[10px] text-cyan-200 font-mono">
                            {uploadProgress.status === 'uploading' ? (isAr ? 'رفع بايتات' : 'Byte Stream') : (isAr ? 'معالجة SQL' : 'DuckDB Kernel')}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-300">
                          {isAr ? 'معالجة مباشرة في الذاكرة دون تجميد الواجهة' : 'Streaming set-based ingestion without UI lock'}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-baseline gap-1">
                      <span className="text-3xl font-black font-mono tracking-tight text-white tabular-nums drop-shadow-sm">
                        {uploadProgress.percent}
                      </span>
                      <span className="text-lg font-bold text-cyan-400 font-mono">%</span>
                    </div>
                  </div>

                  {/* Progress Bar with glowing active shimmer */}
                  <div className="relative w-full bg-slate-950/70 rounded-full h-3 overflow-hidden p-0.5 border border-slate-700/80">
                    <div
                      className={`h-full rounded-full transition-all duration-200 ease-out relative ${
                        uploadProgress.status === 'done'
                          ? 'bg-gradient-to-r from-emerald-500 to-teal-400'
                          : uploadProgress.status === 'error'
                            ? 'bg-gradient-to-r from-rose-600 to-amber-600'
                            : 'bg-gradient-to-r from-blue-500 via-cyan-400 to-emerald-400'
                      }`}
                      style={{ width: `${Math.max(2, uploadProgress.percent)}%` }}
                    >
                      {uploadProgress.status !== 'done' && uploadProgress.status !== 'error' && (
                        <div className="absolute inset-0 bg-white/25 animate-pulse rounded-full" />
                      )}
                    </div>
                  </div>

                  {/* Stage Description & Real-Time Elapsed Timer */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1.5 text-xs text-slate-200">
                    <div className="flex items-center gap-1.5 truncate">
                      <span className="font-semibold text-cyan-200">
                        {isAr ? uploadProgress.stage_ar : uploadProgress.stage_en}
                      </span>
                    </div>

                    <div className="flex items-center gap-2.5 shrink-0 text-slate-400 font-mono text-[11px]">
                      {uploadProgress.bytesUploaded && uploadProgress.bytesTotal ? (
                        <span className="bg-slate-800/80 px-2 py-0.5 rounded border border-slate-700 text-slate-300">
                          {(uploadProgress.bytesUploaded / (1024 * 1024)).toFixed(2)} MB / {(uploadProgress.bytesTotal / (1024 * 1024)).toFixed(2)} MB
                        </span>
                      ) : uploadProgress.rows_processed ? (
                        <span className="bg-slate-800/80 px-2 py-0.5 rounded border border-slate-700 text-emerald-300 font-bold">
                          {uploadProgress.rows_processed.toLocaleString()} {isAr ? 'سجل' : 'rows'}
                        </span>
                      ) : null}

                      <span className="flex items-center gap-1 bg-slate-800/80 px-2 py-0.5 rounded border border-slate-700 text-cyan-300">
                        <Clock className="w-3 h-3 text-cyan-400" />
                        <span className="tabular-nums font-bold">{elapsedSeconds.toFixed(1)}s</span>
                      </span>
                    </div>
                  </div>
                </div>
              )}

              <div
                onClick={() => !isProcessingFile && fileInputRef.current?.click()}
                className={`border-2 border-dashed rounded-lg p-8 text-center transition flex flex-col items-center justify-center gap-2 ${
                  isProcessingFile ? 'cursor-not-allowed opacity-80' : 'cursor-pointer'
                } ${
                  selectedFile
                    ? 'border-emerald-400 bg-emerald-50/30'
                    : 'border-slate-300 hover:border-[#2196F3] bg-slate-50/50 hover:bg-blue-50/20'
                }`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".xlsx,.xls,.csv"
                  className="hidden"
                  onChange={handleFileChange}
                  disabled={isProcessingFile}
                />
                <div className="p-3 bg-white rounded-full shadow-xs border border-slate-200">
                  <UploadCloud className="w-6 h-6 text-[#2196F3]" />
                </div>
                <div>
                  <p className="text-xs font-bold text-slate-700">
                    {selectedFile ? selectedFile.name : (hubT.dragDropTitle || (isAr ? 'اسحب وأفلت ملف إكسيل (.xlsx, .xls) أو CSV هنا' : 'Drag & Drop your Excel (.xlsx, .xls) or CSV file here'))}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    {selectedFile ? `${(selectedFile.size / 1024).toFixed(1)} KB` : (hubT.dragDropSub || (isAr ? 'أو انقر لاختيار الملف من جهاز الكمبيوتر' : 'or click to browse from your computer'))}
                  </p>
                </div>
              </div>
            </div>

            {/* Live Data Preview & Column Mapping Table */}
            {inspectData && (
              <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-2">
                    <Table className="w-4 h-4 text-[#2196F3]" />
                    <span>{hubT.previewTitle || (isAr ? 'معاينة البيانات ومطابقة الأعمدة الذكية' : 'Data Preview & Column Mapping')}</span>
                    <span className="text-[11px] font-normal text-slate-500">
                      ({inspectData.rowCount} {isAr ? 'صف مكتشف' : 'rows detected'})
                    </span>
                  </h3>

                  <button
                    onClick={handleCommitTypedImport}
                    disabled={isProcessingFile}
                    className="flex items-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
                  >
                    <Check className="w-4 h-4" />
                    <span>
                      {isProcessingFile 
                        ? (isAr ? `جاري المعالجة (${uploadProgress?.percent ?? 0}%)...` : `Processing (${uploadProgress?.percent ?? 0}%)...`) 
                        : (hubT.commitImport || (isAr ? 'اعتماد وحفظ في قاعدة بيانات DuckDB' : 'Commit & Save to DuckDB Workspace'))}
                    </span>
                  </button>
                </div>

                {/* Preview Grid */}
                <div className="border border-slate-200 rounded overflow-x-auto max-h-72">
                  <table className="w-full text-[12px] border-collapse">
                    <thead className="bg-[#343D46] text-white sticky top-0">
                      <tr>
                        {inspectData.columns.map((c, i) => (
                          <th key={i} className="px-3 py-2 text-left font-semibold border-r border-[#2A3138] truncate whitespace-nowrap">
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 bg-white">
                      {inspectData.previewRows.slice(0, 8).map((row, rIdx) => (
                        <tr key={rIdx} className="hover:bg-blue-50/40">
                          {inspectData.columns.map((c, cIdx) => (
                            <td key={cIdx} className="px-3 py-1.5 border-r border-slate-100 truncate whitespace-nowrap text-slate-700">
                              {String(row[c] ?? '')}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 2: MICROSOFT SQL SERVER ERP CONNECTOR                                 */}
        {/* ========================================================================= */}
        {activeConnector === 'sql' && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
              <div className="flex items-center justify-between border-b border-slate-200 pb-3">
                <div className="flex items-center gap-2">
                  <Server className="w-5 h-5 text-[#2196F3]" />
                  <div>
                    <h3 className="text-sm font-bold text-slate-800">
                      {isAr ? 'الربط المباشر مع خادم Microsoft SQL Server ERP' : 'Direct Microsoft SQL Server ERP Integration'}
                    </h3>
                    <p className="text-xs text-slate-500">
                      {isAr ? 'سحب مباشر لجداول الأصناف، حركات المبيعات، ومخزون المستودعات عبر ODBC' : 'Direct SQL query and table ingestion for SKUs, inventory, and historical sales transactions'}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={handleTestSqlServer}
                    disabled={sqlTestState === 'testing'}
                    className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-300 rounded text-xs font-semibold transition cursor-pointer"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${sqlTestState === 'testing' ? 'animate-spin' : ''}`} />
                    <span>{hubT.sqlTestConn || (isAr ? 'اختبار الاتصال' : 'Test Connection')}</span>
                  </button>

                  <button
                    onClick={handleImportSqlServer}
                    disabled={isSyncingSql}
                    className="flex items-center gap-1.5 px-4 py-1.5 bg-[#2196F3] hover:bg-blue-600 text-white rounded text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
                  >
                    <Check className="w-3.5 h-3.5" />
                    <span>{isSyncingSql ? 'Syncing...' : (hubT.sqlSyncNow || (isAr ? 'سحب ومزامنة البيانات الآن' : 'Sync ERP Data Now'))}</span>
                  </button>
                </div>
              </div>

              {/* Test Status Banner */}
              {sqlTestResult && (
                <div className={`p-3 rounded border text-xs flex items-center justify-between ${
                  sqlTestResult.success
                    ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                    : 'bg-rose-50 border-rose-300 text-rose-900'
                }`}>
                  <div className="flex items-center gap-2">
                    {sqlTestResult.success ? <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" /> : <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />}
                    <span>{sqlTestResult.message || sqlTestResult.error}</span>
                  </div>
                  {sqlTestResult.driver_used && (
                    <span className="text-[10px] px-2 py-0.5 rounded bg-emerald-200/60 font-semibold">
                      {sqlTestResult.driver_used}
                    </span>
                  )}
                </div>
              )}

              {/* Form Grid */}
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4 pt-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {hubT.sqlServerHost || (isAr ? 'عنوان الخادم' : 'Server Host / Instance')}
                  </label>
                  <input
                    type="text"
                    value={sqlHost}
                    onChange={e => setSqlHost(e.target.value)}
                    className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none font-mono"
                    placeholder="e.g. localhost\SQLEXPRESS or erp.example.com"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {isAr ? 'المنفذ (Port)' : 'Port'}
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={65535}
                    value={sqlPort || ''}
                    onChange={e => setSqlPort(Number(e.target.value) || 1433)}
                    className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none font-mono"
                    placeholder="1433"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {hubT.sqlDatabase || (isAr ? 'اسم قاعدة البيانات' : 'Database Name')}
                  </label>
                  <input
                    type="text"
                    value={sqlDb}
                    onChange={e => setSqlDb(e.target.value)}
                    className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none font-mono"
                    placeholder="e.g. ERP_SupplyChain_DW"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {hubT.sqlAuthMode || (isAr ? 'نوع المصادقة' : 'Authentication')}
                  </label>
                  <select
                    value={sqlAuthMode}
                    onChange={e => setSqlAuthMode(e.target.value as any)}
                    className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none cursor-pointer"
                  >
                    <option value="sql">{hubT.sqlUserPassAuth || 'SQL Server Authentication'}</option>
                    <option value="windows">{hubT.sqlWindowsAuth || 'Windows Integrated Authentication'}</option>
                  </select>
                </div>
              </div>

              {sqlAuthMode === 'sql' && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      {hubT.sqlUsername || (isAr ? 'اسم المستخدم' : 'Username')}
                    </label>
                    <input
                      type="text"
                      value={sqlUser}
                      onChange={e => setSqlUser(e.target.value)}
                      placeholder="e.g. erp_readonly"
                      className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      {hubT.sqlPassword || (isAr ? 'كلمة المرور' : 'Password')}
                    </label>
                    <input
                      type="password"
                      value={sqlPass}
                      onChange={e => setSqlPass(e.target.value)}
                      placeholder={isAr ? 'أدخل كلمة المرور' : 'Enter password'}
                      className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none"
                    />
                  </div>
                </div>
              )}

              {/* TLS TrustServerCertificate toggle */}
              <div className="flex items-center gap-2">
                <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={sqlTrustCert}
                    onChange={e => setSqlTrustCert(e.target.checked)}
                    className="rounded text-[#2196F3]"
                  />
                  <span>
                    {isAr
                      ? 'الوثوق بشهادة الخادم الموقعة ذاتياً (TrustServerCertificate)'
                      : 'Trust self-signed server TLS certificate (TrustServerCertificate=yes)'}
                  </span>
                </label>
              </div>

              {/* Table Mapping & Custom SQL */}
              <div className="border-t border-slate-200 pt-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                    {isAr ? 'مخطط الجداول والاستعلامات' : 'Table Mapping & Query Options'}
                  </h4>

                  <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={sqlUseCustomQuery}
                      onChange={e => setSqlUseCustomQuery(e.target.checked)}
                      className="rounded text-[#2196F3]"
                    />
                    <span>{isAr ? 'استخدام استعلام SQL مخصص' : 'Use Custom SQL Query'}</span>
                  </label>
                </div>

                {!sqlUseCustomQuery ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        {isAr ? 'جدول الأصناف (Items Table / View)' : 'Items Table / View'}
                      </label>
                      <input
                        type="text"
                        value={sqlItemsTable}
                        onChange={e => setSqlItemsTable(e.target.value)}
                        placeholder="dbo.Dim_Item"
                        className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none font-mono"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        {isAr ? 'جدول المبيعات (اختياري)' : 'Sales History Table / View (Optional)'}
                      </label>
                      <input
                        type="text"
                        value={sqlSalesTable}
                        onChange={e => setSqlSalesTable(e.target.value)}
                        placeholder="dbo.Fact_Sales_History"
                        className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none font-mono"
                      />
                    </div>
                  </div>
                ) : (
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      {isAr ? 'استعلام SQL المباشر' : 'Custom SQL Query'}
                    </label>
                    <textarea
                      rows={3}
                      value={sqlCustomQuery}
                      onChange={e => setSqlCustomQuery(e.target.value)}
                      placeholder="SELECT ItemCode AS code, Description AS description, OnHand AS on_hand, PurchasePrice AS purchase_price FROM dbo.Dim_Item WHERE IsActive = 1"
                      className="w-full px-3 py-2 text-xs font-mono rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none"
                    />
                  </div>
                )}

                {/* Save Profile Checkbox */}
                <div className="pt-2 flex items-center gap-3">
                  <label className="flex items-center gap-2 text-xs text-slate-700 font-medium cursor-pointer">
                    <input
                      type="checkbox"
                      checked={sqlSaveProfile}
                      onChange={e => setSqlSaveProfile(e.target.checked)}
                      className="rounded text-[#2196F3]"
                    />
                    <span>{hubT.sqlSaveProfile || 'Save connection profile for 1-click re-sync'}</span>
                  </label>

                  {sqlSaveProfile && (
                    <input
                      type="text"
                      value={sqlProfileName}
                      onChange={e => setSqlProfileName(e.target.value)}
                      className="px-2.5 py-1 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none max-w-xs"
                      placeholder={isAr ? 'مثال: خادم الإنتاج الرئيسي' : 'e.g. Production SQL Server ERP'}
                    />
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 3: LOCAL EMBEDDED DATABASES (DUCKDB / SQLITE)                         */}
        {/* ========================================================================= */}
        {activeConnector === 'local_db' && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
              <div className="flex items-center gap-2 border-b border-slate-200 pb-3">
                <HardDrive className="w-5 h-5 text-amber-600" />
                <div>
                  <h3 className="text-sm font-bold text-slate-800">
                    {isAr ? 'استيراد من قواعد بيانات DuckDB و SQLite المحلية' : 'Local Embedded DuckDB & SQLite Ingestion'}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {isAr ? 'قراءة ومعاينة الجداول مباشرة من ملفات .duckdb أو .sqlite أو .db على جهازك' : 'Directly inspect and extract tables from local .duckdb, .sqlite, or .db files'}
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="md:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {hubT.localDbFile || (isAr ? 'ملف قاعدة البيانات (.duckdb / .sqlite / .db)' : 'Select .duckdb / .sqlite / .db File')}
                  </label>
                  <div className="flex items-center gap-2">
                    <div className="flex-1 px-3 py-1.5 text-xs rounded border border-slate-300 bg-slate-50 text-slate-700 flex items-center justify-between gap-2 min-h-[32px]">
                      {localDbFile ? (
                        <>
                          <span className="font-mono font-semibold text-slate-800 truncate" dir="ltr">
                            {localDbFile.name}
                          </span>
                          <span className="text-[11px] font-semibold text-slate-500 bg-white px-2 py-0.5 rounded border border-slate-200 shrink-0" dir="ltr">
                            {formatFileSize(localDbFile.size)}
                          </span>
                        </>
                      ) : (
                        <span className="text-slate-400">
                          {hubT.noDbFileSelected || (isAr ? 'لم يتم اختيار ملف بعد — انقر على تصفح لاختيار ملف .duckdb أو .sqlite أو .db' : 'No database file selected yet — click Browse to pick a .duckdb, .sqlite, or .db file')}
                        </span>
                      )}
                    </div>
                    <input
                      ref={localDbFileRef}
                      type="file"
                      accept=".duckdb,.sqlite,.db"
                      className="hidden"
                      onChange={e => {
                        const f = e.target.files?.[0];
                        if (f) {
                          setLocalDbFile(f);
                          setInspectDbResult(null);
                          setSelectedDbTable('');
                        }
                      }}
                    />
                    <button
                      type="button"
                      onClick={() => localDbFileRef.current?.click()}
                      className="px-3.5 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-300 rounded text-xs font-semibold transition cursor-pointer shrink-0"
                    >
                      {isAr ? 'تصفح...' : 'Browse...'}
                    </button>
                  </div>
                </div>

                <div className="flex items-end">
                  <button
                    onClick={handleInspectLocalDb}
                    disabled={isInspectingDb || !localDbFile}
                    className="w-full flex items-center justify-center gap-2 px-3 py-1.5 bg-[#2196F3] hover:bg-blue-600 text-white rounded text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isInspectingDb ? 'animate-spin' : ''}`} />
                    <span>{hubT.inspectTables || (isAr ? 'فحص الجداول والمخطط' : 'Inspect Tables & Schema')}</span>
                  </button>
                </div>
              </div>

              {/* Inspection Results */}
              {inspectDbResult && (
                <div className="border border-slate-200 rounded-lg p-4 bg-slate-50/50 space-y-4 pt-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                      <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800 uppercase text-[10px]">
                        {inspectDbResult.file_type}
                      </span>
                      <span>{isAr ? 'تم اكتشاف الجداول التالية:' : 'Discovered Tables:'}</span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2.5">
                      <select
                        value={dbDataCategory}
                        onChange={e => setDbDataCategory(e.target.value as any)}
                        className="px-2.5 py-1 text-xs rounded border border-slate-300 bg-white outline-none cursor-pointer"
                      >
                        <option value="inventory">{isAr ? 'سجل المخزون (Inventory)' : 'Inventory Master'}</option>
                        <option value="sales">{isAr ? 'حركات المبيعات (Sales)' : 'Sales History'}</option>
                      </select>

                      <select
                        value={mergeMode}
                        onChange={e => setMergeMode(e.target.value as any)}
                        className="px-2.5 py-1 text-xs rounded border border-slate-300 bg-white outline-none cursor-pointer"
                      >
                        <option value="merge">{isAr ? 'دمج مع البيانات الحالية' : 'Merge with Existing'}</option>
                        <option value="replace">{isAr ? 'استبدال كامل البيانات' : 'Replace Existing Data'}</option>
                      </select>

                      <button
                        onClick={handleImportLocalDb}
                        disabled={isImportingDb || (!selectedDbTable && !(dbUseCustomQuery && dbCustomQuery.trim()))}
                        className="flex items-center gap-1.5 px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded text-xs font-bold transition cursor-pointer disabled:opacity-50"
                      >
                        <Check className="w-3.5 h-3.5" />
                        <span>{isImportingDb ? (isAr ? 'جاري الاستيراد...' : 'Importing...') : (hubT.importLocalDbNow || 'Import Selected Table')}</span>
                      </button>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {inspectDbResult.tables.map(tbl => {
                      const info = inspectDbResult.table_details[tbl];
                      const colCount = info?.columns?.length || 0;
                      const rowCount = info?.row_count ?? 0;
                      return (
                        <div
                          key={tbl}
                          onClick={() => setSelectedDbTable(tbl)}
                          className={`p-3 rounded border text-xs cursor-pointer transition ${
                            selectedDbTable === tbl
                              ? 'bg-blue-50 border-[#2196F3] text-blue-900 font-bold shadow-xs'
                              : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                          }`}
                        >
                          <div className="font-semibold truncate">{tbl}</div>
                          <div className="text-[11px] text-slate-500 font-normal mt-1 flex items-center gap-2">
                            <span>{rowCount.toLocaleString()} {hubT.rowsLabel || (isAr ? 'صف' : 'rows')}</span>
                            <span>•</span>
                            <span>{colCount} {hubT.columnsLabel || (isAr ? 'عمود' : 'columns')}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {/* Optional Custom SQL Query Toggle */}
                  <div className="border-t border-slate-200 pt-3 space-y-2">
                    <label className="inline-flex items-center gap-2 text-xs text-slate-700 font-medium cursor-pointer">
                      <input
                        type="checkbox"
                        checked={dbUseCustomQuery}
                        onChange={e => setDbUseCustomQuery(e.target.checked)}
                        className="rounded text-[#2196F3]"
                      />
                      <span>{hubT.customSqlOptional || (isAr ? 'استخدام استعلام SQL مخصص للقراءة فقط (اختياري)' : 'Use Optional Read-Only Custom SQL Query')}</span>
                    </label>

                    {dbUseCustomQuery && (
                      <textarea
                        rows={3}
                        value={dbCustomQuery}
                        onChange={e => setDbCustomQuery(e.target.value)}
                        dir="ltr"
                        placeholder={selectedDbTable
                          ? `SELECT * FROM "${selectedDbTable}" WHERE qty > 0`
                          : 'SELECT item_code, location, on_hand FROM items_table'}
                        className="w-full px-3 py-2 text-xs font-mono rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none"
                      />
                    )}
                  </div>

                  {/* Compact 5-Row Preview Table for Selected Table */}
                  {selectedDbTable && inspectDbResult.table_details[selectedDbTable] && (
                    (() => {
                      const tableInfo = inspectDbResult.table_details[selectedDbTable];
                      const previewRows = (tableInfo.preview_rows || tableInfo.preview || []).slice(0, 5);
                      const cols = (tableInfo.columns || []).map(c => c.name);
                      if (cols.length === 0) return null;
                      return (
                        <div className="border border-slate-200 rounded p-3 bg-white space-y-2">
                          <div className="text-xs font-bold text-slate-800 flex items-center justify-between">
                            <span>
                              {isAr
                                ? `معاينة الجدول "${selectedDbTable}" (${(tableInfo.row_count ?? 0).toLocaleString()} صف إجمالي):`
                                : `Preview of "${selectedDbTable}" (${(tableInfo.row_count ?? 0).toLocaleString()} total rows):`}
                            </span>
                            <span className="text-[11px] font-normal text-slate-400">
                              {isAr ? 'أول 5 صفوف' : 'First 5 rows'}
                            </span>
                          </div>
                          {previewRows.length === 0 ? (
                            <div className="text-xs text-slate-400 py-3 text-center">
                              {isAr ? 'الجدول فارغ (0 صفوف).' : 'Table has 0 rows.'}
                            </div>
                          ) : (
                            <div className="overflow-x-auto max-h-48 border border-slate-200 rounded">
                              <table className={`w-full text-[11px] border-collapse ${isAr ? 'text-right' : 'text-left'}`}>
                                <thead className="bg-[#343D46] text-white">
                                  <tr>
                                    {cols.slice(0, 8).map((c, i) => (
                                      <th key={i} className="px-2.5 py-1 font-semibold border-e border-[#2A3138]">
                                        {c}
                                      </th>
                                    ))}
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                  {previewRows.map((r, rIdx) => (
                                    <tr key={rIdx}>
                                      {cols.slice(0, 8).map((c, cIdx) => (
                                        <td key={cIdx} className="px-2.5 py-1 truncate border-e border-slate-50 text-slate-600 max-w-[180px]">
                                          {String(r[c] ?? '')}
                                        </td>
                                      ))}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>
                      );
                    })()
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 4: REST API / GOOGLE SHEETS CONNECTOR                                 */}
        {/* ========================================================================= */}
        {activeConnector === 'api' && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
                <div className="flex items-center gap-2">
                  <Globe className="w-5 h-5 text-indigo-600" />
                  <div>
                    <h3 className="text-sm font-bold text-slate-800">
                      {isAr ? 'تغذية الويب المباشرة (Google Sheets أو REST API)' : 'Cloud Google Sheets & REST API Web Feed'}
                    </h3>
                    <p className="text-xs text-slate-500">
                      {isAr
                        ? 'اختر Google Sheets للصق رابط الشيت مباشرة، أو REST API لربط نقاط نهاية JSON الموثقة'
                        : 'Choose Google Sheets to paste a standard sheet link directly, or REST API for authenticated JSON endpoints'}
                    </p>
                  </div>
                </div>

                {/* Clean Segmented Mode Switch */}
                <div className="inline-flex rounded-lg border border-slate-300 bg-slate-100 p-0.5 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setWebFeedMode('google_sheets');
                      setApiPreview(null);
                    }}
                    className={`px-3 py-1.5 rounded-md font-semibold transition cursor-pointer ${
                      webFeedMode === 'google_sheets'
                        ? 'bg-white text-emerald-700 shadow-2xs border border-emerald-200'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {isAr ? 'Google Sheets (رابط مباشر)' : 'Google Sheets (Direct Link)'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setWebFeedMode('api_url');
                      setApiPreview(null);
                    }}
                    className={`px-3 py-1.5 rounded-md font-semibold transition cursor-pointer ${
                      webFeedMode === 'api_url'
                        ? 'bg-white text-indigo-700 shadow-2xs border border-indigo-200'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    REST API (JSON)
                  </button>
                </div>
              </div>

              <div className="space-y-3">
                {webFeedMode === 'google_sheets' && (
                  <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 flex items-center gap-2">
                    <FileSpreadsheet className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span>
                      {isAr
                        ? 'فعّل مشاركة العرض لأي شخص لديه الرابط والصق رابط الشيت العادي هنا (سيتم تحويله تلقائياً إلى CSV).'
                        : "Enable 'Anyone with the link can view' and paste the normal Google Sheets URL here (auto-converted to CSV)."}
                    </span>
                  </div>
                )}

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {webFeedMode === 'google_sheets'
                      ? (isAr ? 'رابط Google Sheets' : 'Google Sheets URL')
                      : (hubT.apiUrl || (isAr ? 'رابط نقطة النهاية (JSON REST Endpoint)' : 'REST API Endpoint URL (JSON / CSV)'))}
                  </label>
                  <input
                    type="url"
                    value={apiUrl}
                    onChange={e => setApiUrl(e.target.value)}
                    className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none font-mono"
                    placeholder={
                      webFeedMode === 'google_sheets'
                        ? 'https://docs.google.com/spreadsheets/d/.../edit#gid=0'
                        : 'https://api.example.com/v1/inventory/items'
                    }
                  />
                </div>

                {webFeedMode === 'api_url' && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        {hubT.authHeaderName || (isAr ? 'اسم ترويسة المصادقة (اختياري)' : 'Auth Header Name (Optional)')}
                      </label>
                      <input
                        type="text"
                        value={apiHeaderName}
                        onChange={e => setApiHeaderName(e.target.value)}
                        className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none"
                        placeholder="e.g. Authorization or X-API-Key"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        {hubT.authTokenVal || (isAr ? 'مفتاح API / Token (اختياري)' : 'Bearer Token / API Key (Optional)')}
                      </label>
                      <input
                        type="password"
                        value={apiAuthToken}
                        onChange={e => setApiAuthToken(e.target.value)}
                        className="w-full px-3 py-1.5 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none"
                        placeholder="Bearer token or secret key"
                      />
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                  <div className="flex flex-wrap items-center gap-3">
                    <select
                      value={apiCategory}
                      onChange={e => setApiCategory(e.target.value as any)}
                      className="px-2.5 py-1 text-xs rounded border border-slate-300 bg-white outline-none cursor-pointer"
                    >
                      <option value="inventory">{isAr ? 'سجل المخزون (Inventory)' : 'Inventory Master'}</option>
                      <option value="sales">{isAr ? 'حركات المبيعات (Sales)' : 'Sales History'}</option>
                    </select>

                    <select
                      value={mergeMode}
                      onChange={e => setMergeMode(e.target.value as any)}
                      className="px-2.5 py-1 text-xs rounded border border-slate-300 bg-white outline-none cursor-pointer"
                    >
                      <option value="merge">{isAr ? 'دمج مع البيانات الحالية' : 'Merge with Existing'}</option>
                      <option value="replace">{isAr ? 'استبدال كامل البيانات' : 'Replace Existing Data'}</option>
                    </select>

                    <label className="flex items-center gap-2 text-xs text-slate-700 font-medium cursor-pointer">
                      <input
                        type="checkbox"
                        checked={apiSaveProfile}
                        onChange={e => setApiSaveProfile(e.target.checked)}
                        className="rounded text-[#2196F3]"
                      />
                      <span>{isAr ? 'حفظ الرابط للمزامنة' : 'Save feed for 1-click sync'}</span>
                    </label>

                    {apiSaveProfile && (
                      <input
                        type="text"
                        value={apiProfileName}
                        onChange={e => setApiProfileName(e.target.value)}
                        className="px-2.5 py-1 text-xs rounded border border-slate-300 bg-white focus:border-[#2196F3] outline-none max-w-xs"
                        placeholder={webFeedMode === 'google_sheets' ? (isAr ? 'اسم الشيت المحفوظ' : 'e.g. Monthly Sales Sheet') : (isAr ? 'اسم ملف API المحفوظ' : 'e.g. ERP REST Feed')}
                      />
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={handlePreviewApi}
                      disabled={isPreviewingApi || !apiUrl.trim()}
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-300 rounded text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                    >
                      <RefreshCw className={`w-3.5 h-3.5 ${isPreviewingApi ? 'animate-spin' : ''}`} />
                      <span>{hubT.previewFeed || (isAr ? 'سحب ومعاينة البيانات' : 'Fetch & Preview')}</span>
                    </button>

                    <button
                      onClick={handleImportApi}
                      disabled={isImportingApi || !apiUrl.trim()}
                      className="flex items-center gap-1.5 px-4 py-1.5 bg-[#2196F3] hover:bg-blue-600 text-white rounded text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>{isImportingApi ? (isAr ? 'جاري الاستيراد...' : 'Ingesting...') : (hubT.importApiNow || (isAr ? 'اعتماد واستيراد بيانات الرابط' : 'Ingest Feed Now'))}</span>
                    </button>
                  </div>
                </div>

                {/* API Preview Rows */}
                {apiPreview && (
                  <div className="border border-slate-200 rounded mt-4 p-3 bg-slate-50/50 space-y-2">
                    <div className="text-xs font-bold text-slate-800">
                      {isAr ? `تم جلب ${apiPreview.row_count} سجل بنجاح:` : `Successfully fetched ${apiPreview.row_count} records:`}
                    </div>
                    <div className="overflow-x-auto max-h-48 border border-slate-200 rounded bg-white">
                      <table className={`w-full text-[11px] border-collapse ${isAr ? 'text-right' : 'text-left'}`}>
                        <thead className="bg-[#343D46] text-white">
                          <tr>
                            {apiPreview.columns.slice(0, 8).map((c, i) => (
                              <th key={i} className="px-2.5 py-1 font-semibold border-e border-[#2A3138]">
                                {c}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {apiPreview.preview_rows.slice(0, 5).map((r, rIdx) => (
                            <tr key={rIdx}>
                              {apiPreview.columns.slice(0, 8).map((c, cIdx) => (
                                <td key={cIdx} className="px-2.5 py-1 truncate border-e border-slate-50 text-slate-600">
                                  {String(r[c] ?? '')}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 5: INGESTION AUDIT LOG                                                */}
        {/* ========================================================================= */}
        {activeConnector === 'logs' && (
          <div className="bg-white rounded-lg border border-[#D1D5DB] p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div className="flex items-center gap-2">
                <Clock className="w-5 h-5 text-slate-600" />
                <div>
                  <h3 className="text-sm font-bold text-slate-800">
                    {isAr ? 'سجل عمليات تغذية البيانات (Ingestion Audit Trail)' : 'Data Ingestion Audit Trail'}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {isAr ? 'تتبع تاريخي شامل لجميع عمليات السحب، الملفات المرفوعة، والمزامنة مع ERP' : 'Persistent historical record of all data feeds, file uploads, and ERP synchronizations'}
                  </p>
                </div>
              </div>

              <button
                onClick={loadLogsAndConnections}
                disabled={isLoadingLogs}
                className="flex items-center gap-1.5 px-3 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-300 rounded text-xs font-semibold transition cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isLoadingLogs ? 'animate-spin' : ''}`} />
                <span>{isAr ? 'تحديث السجل' : 'Refresh'}</span>
              </button>
            </div>

            {logs.length === 0 ? (
              <div className="text-center py-12 text-slate-400 text-xs">
                {hubT.noLogsYet || (isAr ? 'لا توجد سجلات تغذية بيانات حتى الآن.' : 'No data ingestion events recorded yet.')}
              </div>
            ) : (
              <div className="border border-slate-200 rounded overflow-x-auto">
                <table className={`w-full text-[12px] border-collapse ${isAr ? 'text-right' : 'text-left'}`}>
                  <thead className="bg-[#343D46] text-white">
                    <tr>
                      <th className="px-3 py-2 font-semibold border-e border-[#2A3138]">{hubT.logTime || 'Timestamp'}</th>
                      <th className="px-3 py-2 font-semibold border-e border-[#2A3138]">{hubT.logSource || 'Source'}</th>
                      <th className="px-3 py-2 font-semibold border-e border-[#2A3138]">{hubT.logCategory || 'Category'}</th>
                      <th className="px-3 py-2 font-semibold border-e border-[#2A3138]">{hubT.logRows || 'Rows Processed'}</th>
                      <th className="px-3 py-2 font-semibold border-e border-[#2A3138]">{hubT.logStatus || 'Status'}</th>
                      <th className="px-3 py-2 font-semibold">{isAr ? 'التفاصيل' : 'Details'}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 bg-white">
                    {logs.map((log) => {
                      const isErr = log.status === 'error' || log.status === 'failed';
                      return (
                        <tr key={log.id} className="hover:bg-slate-50/70 align-top">
                          <td className="px-3 py-2 text-slate-600 whitespace-nowrap">
                            {new Date(log.created_at).toLocaleString(language === 'ar' ? 'ar-EG' : 'en-US')}
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span className={`px-2 py-0.5 rounded text-[11.5px] font-bold uppercase ${
                              log.source_type === 'sql_server' ? 'bg-blue-100 text-blue-800' :
                              log.source_type === 'excel' || log.source_type === 'direct_duckdb' ? 'bg-emerald-100 text-emerald-800' :
                              log.source_type === 'duckdb_sqlite' ? 'bg-amber-100 text-amber-800' : 'bg-indigo-100 text-indigo-800'
                            }`}>
                              {log.source_type}
                            </span>
                          </td>
                          <td className="px-3 py-2 text-slate-700 font-medium capitalize">
                            {log.data_category}
                          </td>
                          <td className="px-3 py-2 font-mono font-bold text-slate-800">
                            {log.rows_processed.toLocaleString()}
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            {isErr ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-50 border border-rose-200 text-rose-700 font-semibold text-[11.5px]">
                                <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                                <span>{isAr ? 'فشل' : log.status}</span>
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 font-semibold text-[11.5px]">
                                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                                <span>{isAr ? 'ناجح' : log.status}</span>
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-slate-500 text-[12px] max-w-md">
                            <div className="truncate font-medium text-slate-700">{log.source_name}</div>
                            {isErr && log.error_message && (
                              <div className="text-[11px] text-rose-600 mt-0.5 break-words">
                                {log.error_message}
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
