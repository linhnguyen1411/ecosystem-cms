import React, { FormEvent, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ChevronDown, ExternalLink, Plus, Search, SlidersHorizontal, X, Zap } from 'lucide-react';
import AdminPropertyDirectory from '../../../components/admin/AdminPropertyDirectory';
import PaginationBar from '../../../components/common/PaginationBar';
import QuickPostModal from '../components/QuickPostModal';
import DuplicateWarningModal from '../components/DuplicateWarningModal';
import {
  createProperty,
  deleteProperty,
  getProperty,
  getTeamDirectory,
  getUsers,
  invalidateCrmModule,
  listProperties,
  updateProperty,
  type DedupeWarningItem,
  type TeamDirectoryEntry,
} from '../../../services/api';
import type { AppSettings, AuthUser, Property, User } from '../../../types';
import {
  countPropertyStatuses,
  getPropertySaleStatus,
  matchesAdminPropertyStatusFilter,
} from '../../../utils/propertyStatus';
import { formatArea, formatPrice } from '../../../utils/propertyDisplay';
import { sortByCreatedAtDesc } from '../../../utils/propertySort';
import { getPropertyCreatorId } from '../../../utils/propertyCreator';
import { extractHashtagsFromText } from '../../../utils/hashtags';
import { resizeImageFile } from '../../../utils/resizeImageFile';
import { getEffectiveMarketZones, getEffectiveProjectGroups, normalizeProjectName } from '../../../seo/propertyCatalog';
import PropertyFormModal from '../components/PropertyFormModal';
import PropertyPreviewModal from '../components/PropertyPreviewModal';
import ShareTemplatesModal from '../components/ShareTemplatesModal';
import { hasUserPermission } from '../../../app/navigation/sidebarConfig';
import {
  PROPERTY_TYPE_OPTIONS,
  TRANSACTION_TYPE_OPTIONS,
  DIRECTION_OPTIONS,
  LEGAL_STATUS_OPTIONS,
  canonicalOptionValue,
  createEmptyPropertyForm,
} from '../propertyConstants';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

/** 'all' = every listing the user may access, 'personal' = own cart,
 *  'all-teams' = every team cart, 'team:<id>' = one specific team. */
type CartScope = 'all' | 'personal' | 'all-teams' | `team:${string}`;

type Props = {
  onNotify: Notify;
  settings: AppSettings;
  currentUser: AuthUser;
  onPropertySaved?: () => void;
  onOpenAiContent?: (property: Property) => void;
};

export default function PropertiesPage({
  onNotify,
  settings,
  currentUser,
  onPropertySaved,
  onOpenAiContent,
}: Props) {
  const [properties, setProperties] = useState<Property[]>([]);
  const [managedUsers, setManagedUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [propertyFilters, setPropertyFilters] = useState({
    price: 'all',
    area: 'all',
    type: 'all',
    transactionType: 'all',
    status: 'visible',
    creator: 'all',
  });
  const [propertiesPage, setPropertiesPage] = useState(1);
  const [propertiesTotal, setPropertiesTotal] = useState(0);
  const [cartScope, setCartScope] = useState<CartScope>('all');
  const [showFilters, setShowFilters] = useState(false);
  const [teamDirectory, setTeamDirectory] = useState<TeamDirectoryEntry[]>([]);
  const [propertyGalleryIndex, setPropertyGalleryIndex] = useState<{ [key: string]: number }>({});
  const [showAddPropertyModal, setShowAddPropertyModal] = useState(false);
  const [showQuickPostModal, setShowQuickPostModal] = useState(false);
  const [duplicateWarning, setDuplicateWarning] = useState<{
    warnings: DedupeWarningItem[];
    payload: Record<string, unknown>;
  } | null>(null);
  const [searchParams, setSearchParams] = useSearchParams();
  const [editingProperty, setEditingProperty] = useState<Property | null>(null);
  const [pendingHardDelete, setPendingHardDelete] = useState<Property | null>(null);
  const [previewPropertyId, setPreviewPropertyId] = useState<string | null>(null);
  const [shareTemplatesProperty, setShareTemplatesProperty] = useState<Property | null>(null);
  const [newPropertyForm, setNewPropertyForm] = useState(createEmptyPropertyForm);
  const [customProjectMode, setCustomProjectMode] = useState(false);
  const [draggedGalleryIndex, setDraggedGalleryIndex] = useState<number | null>(null);
  const isFirstSearch = useRef(true);

  const detectedPropertyHashtags = useMemo(
    () => extractHashtagsFromText(`${newPropertyForm.rich_description}\n${newPropertyForm.selling_points}`),
    [newPropertyForm.rich_description, newPropertyForm.selling_points],
  );

  useEffect(() => {
    if (searchParams.get('quickPost') !== '1') return;
    setShowQuickPostModal(true);
    const next = new URLSearchParams(searchParams);
    next.delete('quickPost');
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  const loadProperties = async (page = 1, search = searchQuery) => {
    setLoading(true);
    try {
      const cartParams = cartScope === 'personal'
        ? { cart: 'personal' as const }
        : cartScope === 'all-teams'
          ? { cart: 'all-teams' as const }
          : cartScope.startsWith('team:')
            ? { cart: 'team' as const, teamId: cartScope.slice(5) }
            : {};
      const result = await listProperties({
        page,
        limit: 100,
        search: search.trim() || undefined,
        status: propertyFilters.status,
        type: propertyFilters.type !== 'all' ? propertyFilters.type : undefined,
        transactionType: propertyFilters.transactionType !== 'all' ? propertyFilters.transactionType : undefined,
        sort: 'created_at_desc',
        ...cartParams,
      });
      setProperties(result.items);
      setPropertiesPage(result.pagination.page);
      setPropertiesTotal(result.pagination.total);
    } catch (e: any) {
      onNotify(e.message || 'Không tải được danh sách BĐS.', 'error');
      setProperties([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const delay = isFirstSearch.current ? 0 : 350;
    isFirstSearch.current = false;
    const timer = window.setTimeout(() => {
      void loadProperties(1, searchQuery);
    }, delay);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery, propertyFilters.status, propertyFilters.type, propertyFilters.transactionType, cartScope]);

  useEffect(() => {
    void getTeamDirectory()
      .then(setTeamDirectory)
      .catch(() => setTeamDirectory([]));
  }, [currentUser.id]);

  useEffect(() => {
    if (currentUser.role === 'owner' || currentUser.role === 'company') {
      void getUsers()
        .then(setManagedUsers)
        .catch(() => setManagedUsers([]));
    }
  }, [currentUser]);

  const propertyCreatorNameById = useMemo(() => {
    const map = new Map<string, string>();
    for (const user of managedUsers) map.set(user.id, user.name);
    for (const team of teamDirectory) {
      map.set(team.leadUserId, team.leadName);
      for (const member of team.members) map.set(member.userId, member.name);
    }
    map.set(currentUser.id, currentUser.name);
    return map;
  }, [managedUsers, teamDirectory, currentUser]);

  const propertyCreatorFilterOptions = useMemo(() => {
    const ids = new Set<string>();
    for (const property of properties) {
      const creatorId = getPropertyCreatorId(property);
      if (creatorId) ids.add(creatorId);
    }
    return Array.from(ids)
      .map(id => ({ id, name: propertyCreatorNameById.get(id) || id }))
      .sort((a, b) => a.name.localeCompare(b.name, 'vi'));
  }, [properties, propertyCreatorNameById]);

  const propertyStatusCounts = useMemo(() => countPropertyStatuses(properties), [properties]);
  const canManageProperty = (property: Property) =>
    currentUser.role === 'owner' ||
    (currentUser.role as string) === 'super_admin' ||
    currentUser.role === 'company' ||
    getPropertyCreatorId(property) === currentUser.id;
  const projectCatalogGroups = useMemo(() => getEffectiveProjectGroups(settings), [settings]);
  const marketZones = useMemo(() => getEffectiveMarketZones(settings), [settings.market_zones]);

  const filteredProperties = sortByCreatedAtDesc(
    properties.filter(p => {
      const normalizedSearch = searchQuery.toLowerCase();
      const saleStatus = getPropertySaleStatus(p);
      const searchableText = [
        p.title,
        p.location,
        p.type,
        p.transaction_type || '',
        p.legal_status,
        p.direction,
        p.rich_description || p.description || '',
        p.internal_notes || '',
        saleStatus,
      ]
        .join(' ')
        .toLowerCase();
      const matchesSearch = !normalizedSearch || searchableText.includes(normalizedSearch);
      const matchesType = propertyFilters.type === 'all' || p.type === propertyFilters.type;
      const matchesTxn =
        propertyFilters.transactionType === 'all' ||
        (p.transaction_type || 'Bán') === propertyFilters.transactionType;
      const matchesStatus = matchesAdminPropertyStatusFilter(p, propertyFilters.status);
      const creatorId = getPropertyCreatorId(p);
      const matchesCreator = propertyFilters.creator === 'all' || creatorId === propertyFilters.creator;
      let matchesPrice = true;
      if (propertyFilters.price === 'under3') matchesPrice = p.price < 3;
      if (propertyFilters.price === '3to5') matchesPrice = p.price >= 3 && p.price <= 5;
      if (propertyFilters.price === '5to10') matchesPrice = p.price > 5 && p.price <= 10;
      if (propertyFilters.price === 'over10') matchesPrice = p.price > 10;
      let matchesArea = true;
      if (propertyFilters.area === 'under80') matchesArea = p.area < 80;
      if (propertyFilters.area === '80to150') matchesArea = p.area >= 80 && p.area <= 150;
      if (propertyFilters.area === 'over150') matchesArea = p.area > 150;
      return (
        matchesSearch && matchesType && matchesTxn && matchesStatus && matchesCreator && matchesPrice && matchesArea
      );
    }),
  );

  const readImageFiles = async (files: FileList | null): Promise<string[]> => {
    if (!files?.length) return [];

    const imageFiles = Array.from(files).filter(file => file.type.startsWith('image/')).slice(0, 6);
    return Promise.all(imageFiles.map(file => resizeImageFile(file)));
  };

  const openAddPropertyModal = () => {
    setEditingProperty(null);
    setNewPropertyForm(createEmptyPropertyForm());
    setCustomProjectMode(false);
    setShowAddPropertyModal(true);
  };

  const openEditPropertyModal = async (property: Property) => {
    let fullProperty: Property;
    try {
      fullProperty = await getProperty(property.id);
    } catch (e: any) {
      onNotify(e.message || 'Không tải được chi tiết bất động sản.', 'error');
      return;
    }
    setEditingProperty(fullProperty);
    const knownProjects = getEffectiveProjectGroups(settings).flatMap(group => group.projects);
    const hasKnownProject = fullProperty.project_name ? knownProjects.includes(fullProperty.project_name) : false;
    setCustomProjectMode(Boolean(fullProperty.project_name && !hasKnownProject));
    const roundText = (value: unknown) => {
      const parsed = Number(value);
      return Number.isFinite(parsed) ? String(Math.round(parsed * 1000) / 1000) : '';
    };
    setNewPropertyForm({
      title: fullProperty.title,
      transaction_type: fullProperty.transaction_type || 'Bán',
      type: canonicalOptionValue(fullProperty.type, PROPERTY_TYPE_OPTIONS),
      location: fullProperty.location,
      area: roundText(fullProperty.area),
      floor_area: fullProperty.floor_area ? roundText(fullProperty.floor_area) : '',
      price: roundText(fullProperty.price),
      legal_status: canonicalOptionValue(fullProperty.legal_status, LEGAL_STATUS_OPTIONS),
      direction: canonicalOptionValue(fullProperty.direction, DIRECTION_OPTIONS),
      road_width: roundText(fullProperty.road_width),
      floors: fullProperty.floors ? String(fullProperty.floors) : '',
      bedrooms: fullProperty.bedrooms ? String(fullProperty.bedrooms) : '',
      bathrooms: fullProperty.bathrooms ? String(fullProperty.bathrooms) : '',
      garage: Boolean(fullProperty.garage),
      pool: Boolean(fullProperty.pool),
      description: fullProperty.description,
      rich_description: fullProperty.rich_description || '',
      internal_notes: fullProperty.internal_notes || '',
      images: fullProperty.images || '',
      gallery_images: [...(fullProperty.gallery_images || [])],
      sale_status: fullProperty.sale_status || 'available',
      is_featured: Boolean(fullProperty.is_featured),
      selling_points: (fullProperty.selling_points || []).join('\n'),
      project_name: normalizeProjectName(fullProperty.project_name) || fullProperty.project_name || '',
      market_zone: fullProperty.market_zone || '',
      listing_source: fullProperty.listing_source || 'broker',
    });
    setShowAddPropertyModal(true);
  };

  useEffect(() => {
    const editId = searchParams.get('edit');
    if (!editId) return;
    const next = new URLSearchParams(searchParams);
    next.delete('edit');
    setSearchParams(next, { replace: true });
    void openEditPropertyModal({ id: editId } as Property);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams, setSearchParams]);

  const closePropertyModal = () => {
    setShowAddPropertyModal(false);
    setEditingProperty(null);
    setDraggedGalleryIndex(null);
    setCustomProjectMode(false);
    setNewPropertyForm(createEmptyPropertyForm());
  };

  const reorderGalleryImages = (fromIndex: number, toIndex: number) => {
    if (fromIndex === toIndex) return;
    setNewPropertyForm(prev => {
      const gallery = [...prev.gallery_images];
      const [moved] = gallery.splice(fromIndex, 1);
      gallery.splice(toIndex, 0, moved);
      return {
        ...prev,
        gallery_images: gallery,
        images: gallery[0] || ''
      };
    });
  };

  const handlePropertyImageUpload = async (prop: Property, files: FileList | null) => {
    setActionLoading(`upload-prop-${prop.id}`);
    try {
      const uploadedImages = await readImageFiles(files);
      if (!uploadedImages.length) {
        onNotify("Vui lòng chọn file ảnh hợp lệ.", "error");
        return;
      }

      const fullProperty = await getProperty(prop.id);
      const gallery = [...(fullProperty.gallery_images || []), ...uploadedImages].slice(0, 8);
      const updated = await updateProperty(prop.id, {
        images: fullProperty.images || uploadedImages[0],
        gallery_images: gallery,
      });
      setProperties(prev => prev.map(item => item.id === prop.id ? updated : item));
      invalidateCrmModule();
      onNotify("Đã upload và lưu ảnh bất động sản.", "success");
    } catch (e: any) {
      onNotify(e.message || "Lỗi upload ảnh.", "error");
    } finally {
      setActionLoading(null);
    }
  };

  const handleTogglePropertySold = async (prop: Property) => {
    setActionLoading(`sold-prop-${prop.id}`);
    try {
      const updated = await updateProperty(prop.id, {
        sale_status: prop.sale_status === 'sold' ? 'available' : 'sold'
      });
      setProperties(prev => prev.map(item => item.id === prop.id ? updated : item));
      invalidateCrmModule();
      onNotify(updated.sale_status === 'sold' ? "Đã đánh dấu bất động sản là đã bán." : "Đã chuyển bất động sản về trạng thái đang bán.", "success");
    } catch (e: any) {
      onNotify(e.message || "Lỗi cập nhật trạng thái bán.", "error");
    } finally {
      setActionLoading(null);
    }
  };

  const handleTogglePropertyFeatured = async (prop: Property) => {
    setActionLoading(`featured-prop-${prop.id}`);
    try {
      const updated = await updateProperty(prop.id, {
        is_featured: !prop.is_featured
      });
      setProperties(prev => prev.map(item => item.id === prop.id ? updated : item));
      invalidateCrmModule();
      onNotify(updated.is_featured ? "Đã gán BĐS nổi bật." : "Đã bỏ gán BĐS nổi bật.", "success");
    } catch (e: any) {
      onNotify(e.message || "Lỗi cập nhật BĐS nổi bật.", "error");
    } finally {
      setActionLoading(null);
    }
  };

  const buildPropertyCopyText = (prop: Property) => [
    prop.title,
    `Hình thức: ${prop.transaction_type || 'Bán'}`,
    `Loại hình: ${prop.type}`,
    `Vị trí: ${prop.location}`,
    `Giá: ${formatPrice(Number(prop.price) || 0, prop.transaction_type)}`,
    `Diện tích: ${formatArea(prop.area)}`,
    prop.floor_area ? `Diện tích sàn: ${prop.floor_area} m2` : '',
    prop.legal_status ? `Pháp lý: ${prop.legal_status}` : '',
    prop.direction ? `Hướng: ${prop.direction}` : '',
    prop.road_width ? `Đường: ${prop.road_width} m` : '',
    prop.floors ? `Số tầng: ${prop.floors}` : '',
    prop.bedrooms ? `Phòng ngủ: ${prop.bedrooms}` : '',
    prop.bathrooms ? `Phòng tắm: ${prop.bathrooms}` : '',
    prop.garage ? 'Có gara' : '',
    prop.pool ? 'Có hồ bơi' : '',
    `Trạng thái: ${prop.sale_status === 'sold' ? 'Đã bán' : 'Đang bán'}`,
    '',
    prop.rich_description || prop.description,
    '',
    `Điểm nổi bật: ${(prop.selling_points || []).join(', ')}`,
    prop.internal_notes ? `Ghi chú nội bộ: ${prop.internal_notes}` : ''
  ].filter(Boolean).join('\n');

  const submitPropertyPayload = async (
    payload: Record<string, unknown>,
    extra?: Record<string, unknown>,
  ) => {
    setActionLoading(editingProperty ? `edit-prop-${editingProperty.id}` : 'add-property');
    try {
      const body = { ...payload, ...extra };
      if (editingProperty) {
        const property = await updateProperty(editingProperty.id, body);
        setProperties(prev => prev.map(item => item.id === property.id ? property : item));
        setPropertyGalleryIndex(prev => ({ ...prev, [property.id]: 0 }));
        onNotify("Đã cập nhật bất động sản thành công!", "success");
      } else {
        const property = await createProperty(body);
        setProperties(prev => [property, ...prev]);
        onNotify("Thêm bất động sản mới thành công! Tự động chạy chiến dịch marketing.", "success");
      }

      setDuplicateWarning(null);
      invalidateCrmModule();
      onPropertySaved?.();
      closePropertyModal();
    } catch (e: any) {
      if (e?.status === 409 && e?.code === 'duplicate_warning' && Array.isArray(e?.payload?.warnings)) {
        setDuplicateWarning({ warnings: e.payload.warnings as DedupeWarningItem[], payload });
      } else {
        onNotify(e.message || "Không thể lưu bất động sản.", "error");
      }
    } finally {
      setActionLoading(null);
    }
  };

  const handleSaveProperty = async (e: FormEvent) => {
    e.preventDefault();
    const missingSelections = [
      !newPropertyForm.type && 'loại hình',
      !newPropertyForm.transaction_type && 'hình thức',
      !newPropertyForm.legal_status && 'pháp lý',
      !newPropertyForm.direction && 'hướng',
      !newPropertyForm.sale_status && 'trạng thái bán hàng',
      !newPropertyForm.listing_source && 'nguồn tin',
    ].filter((value): value is string => Boolean(value));
    if (missingSelections.length) {
      onNotify(`Vui lòng chọn ${missingSelections.join(', ')} trước khi lưu tin.`, "error");
      return;
    }
    const sellingPoints = newPropertyForm.selling_points.split('\n').map(line => line.trim()).filter(Boolean);
    const fallbackDescription = sellingPoints.join('. ') || newPropertyForm.rich_description || '';
    const payload = {
      ...newPropertyForm,
      area: Number(newPropertyForm.area),
      floor_area: newPropertyForm.floor_area ? Number(newPropertyForm.floor_area) : undefined,
      price: Number(newPropertyForm.price),
      road_width: Number(newPropertyForm.road_width),
      floors: newPropertyForm.floors ? Number(newPropertyForm.floors) : undefined,
      bedrooms: newPropertyForm.bedrooms ? Number(newPropertyForm.bedrooms) : undefined,
      bathrooms: newPropertyForm.bathrooms ? Number(newPropertyForm.bathrooms) : undefined,
      garage: Boolean(newPropertyForm.garage),
      pool: Boolean(newPropertyForm.pool),
      description: fallbackDescription,
      rich_description: newPropertyForm.rich_description || fallbackDescription,
      selling_points: sellingPoints,
      project_name: newPropertyForm.project_name?.trim() || undefined,
      market_zone: newPropertyForm.market_zone || '',
      listing_source: newPropertyForm.listing_source || undefined,
    };

    await submitPropertyPayload(payload);
  };

  const handleSoftDeleteProperty = async (prop: Property) => {
    setActionLoading(`hide-prop-${prop.id}`);
    try {
      const updated = await deleteProperty(prop.id);
      setProperties(prev => prev.map(item => item.id === prop.id ? updated : item));
      invalidateCrmModule();
      onNotify('Đã ẩn sản phẩm khỏi listing công khai. Có thể khôi phục trong CMS.', 'success');
    } catch (e: any) {
      onNotify(e.message || 'Không thể ẩn sản phẩm.', 'error');
    } finally {
      setActionLoading(null);
    }
  };

  const canHardDeleteProperty = (prop: Property) =>
    currentUser.role === 'owner'
    || (currentUser.role as string) === 'super_admin'
    || currentUser.role === 'company'
    || prop.owner_user_id === currentUser.id
    || prop.created_by_user_id === currentUser.id;

  const handleHardDeleteProperty = (prop: Property) => {
    setPendingHardDelete(prop);
  };

  const performHardDelete = async () => {
    const prop = pendingHardDelete;
    if (!prop) return;
    setActionLoading(`delete-prop-${prop.id}`);
    try {
      await deleteProperty(prop.id, { hard: true });
      setProperties(prev => prev.filter(item => item.id !== prop.id));
      setPropertiesTotal(total => Math.max(0, total - 1));
      invalidateCrmModule();
      onNotify('Đã xóa vĩnh viễn bất động sản.', 'success');
    } catch (e: any) {
      onNotify(e.message || 'Không thể xóa vĩnh viễn.', 'error');
    } finally {
      setActionLoading(null);
      setPendingHardDelete(null);
    }
  };

  const handleRestoreProperty = async (prop: Property) => {
    setActionLoading(`restore-prop-${prop.id}`);
    try {
      const updated = await updateProperty(prop.id, { sale_status: 'available' });
      setProperties(prev => prev.map(item => item.id === prop.id ? updated : item));
      invalidateCrmModule();
      onNotify('Đã khôi phục sản phẩm về listing công khai.', 'success');
    } catch (e: any) {
      onNotify(e.message || 'Không thể khôi phục sản phẩm.', 'error');
    } finally {
      setActionLoading(null);
    }
  };


  const activeFilterCount =
    (cartScope !== 'all' ? 1 : 0) +
    (propertyFilters.price !== 'all' ? 1 : 0) +
    (propertyFilters.area !== 'all' ? 1 : 0) +
    (propertyFilters.type !== 'all' ? 1 : 0) +
    (propertyFilters.transactionType !== 'all' ? 1 : 0) +
    (propertyFilters.status !== 'visible' ? 1 : 0) +
    (propertyFilters.creator !== 'all' ? 1 : 0);

  return (
    <div className="space-y-4 sm:space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">Danh sách Bất động sản</h2>
          <p className="text-xs text-slate-400 sm:text-sm">Chi tiết thông tin bất động sản, sổ đỏ, và tính năng tiếp thị tự động.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowQuickPostModal(true)}
            className="bg-gradient-to-r from-amber-500 to-rose-600 hover:brightness-110 text-white font-bold text-xs sm:text-sm px-4 py-2.5 rounded-xl flex items-center justify-center gap-2 shadow-lg shadow-rose-600/25 transition-all"
          >
            <Zap className="w-4 h-4" />
            <span>⚡ Đăng nhanh 1 chạm</span>
          </button>
          <a
            href="/"
            target="_blank"
            rel="noreferrer"
            className="bg-slate-800 hover:bg-slate-700 text-slate-300 font-medium text-xs sm:text-sm px-3.5 py-2.5 rounded-xl flex items-center justify-center gap-2 transition-all border border-slate-700"
          >
            <ExternalLink className="w-4 h-4 text-slate-400" />
            <span>Xem Public</span>
          </a>
          <button
            type="button"
            onClick={openAddPropertyModal}
            className="bg-rose-600 hover:bg-rose-500 text-white font-semibold text-xs sm:text-sm px-4 py-2.5 rounded-xl flex items-center justify-center gap-2 shadow-lg hover:shadow-rose-600/25 transition-all"
          >
            <Plus className="w-4 h-4" />
            <span>+ Thêm BĐS</span>
          </button>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <div className="relative min-w-0 flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
          <input value={searchQuery} onChange={e => setSearchQuery(e.target.value)} placeholder="Tìm BĐS..." className="w-full bg-slate-950 border border-slate-800 rounded-xl pl-9 pr-9 py-2.5 text-xs text-slate-200 outline-none focus:border-rose-500" />
          {searchQuery && (
            <button type="button" onClick={() => setSearchQuery('')} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500">
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
        <button
          type="button"
          onClick={() => setShowFilters(v => !v)}
          aria-expanded={showFilters}
          className="inline-flex min-h-10 shrink-0 items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs font-semibold text-slate-200 md:hidden"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          Bộ lọc
          {activeFilterCount > 0 && (
            <span className="rounded-full bg-rose-600 px-1.5 py-0.5 text-2xs font-bold text-white">{activeFilterCount}</span>
          )}
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showFilters ? 'rotate-180' : ''}`} />
        </button>
      </div>

      <div className="rounded-2xl border border-slate-900 bg-slate-900/35 p-3 sm:p-4">
        <div className={`${showFilters ? 'grid' : 'hidden'} grid-cols-2 gap-2 sm:grid-cols-3 sm:gap-3 md:grid xl:grid-cols-7`}>
          <div className="col-span-2 space-y-1 sm:col-span-1">
            <label className="block text-2xs font-semibold uppercase text-slate-500">Giỏ hàng</label>
            <select
              value={cartScope}
              onChange={e => setCartScope(e.target.value as CartScope)}
              className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200"
            >
              <option value="all">Tất cả (được xem)</option>
              <option value="personal">Giỏ hàng cá nhân</option>
              {teamDirectory.length > 0 && <option value="all-teams">Tất cả team</option>}
              {teamDirectory.map(team => (
                <option key={team.id} value={`team:${team.id}`}>
                  {team.role === 'lead' ? '★ ' : ''}Team của {team.leadName}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label className="block text-2xs font-semibold uppercase text-slate-500">Khoảng giá</label>
            <select value={propertyFilters.price} onChange={e => setPropertyFilters({ ...propertyFilters, price: e.target.value })} className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200">
              <option value="all">Tất cả giá</option>
              <option value="under3">Dưới 3 tỷ</option>
              <option value="3to5">3 - 5 tỷ</option>
              <option value="5to10">5 - 10 tỷ</option>
              <option value="over10">Trên 10 tỷ</option>
            </select>
          </div>
          <div className="space-y-1">
            <label className="block text-2xs font-semibold uppercase text-slate-500">Khu vực / diện tích</label>
            <select value={propertyFilters.area} onChange={e => setPropertyFilters({ ...propertyFilters, area: e.target.value })} className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200">
              <option value="all">Tất cả diện tích</option>
              <option value="under80">Dưới 80 m²</option>
              <option value="80to150">80 - 150 m²</option>
              <option value="over150">Trên 150 m²</option>
            </select>
          </div>
          <div className="space-y-1">
            <label className="block text-2xs font-semibold uppercase text-slate-500">Loại hình</label>
            <select value={propertyFilters.type} onChange={e => setPropertyFilters({ ...propertyFilters, type: e.target.value })} className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200">
              <option value="all">Tất cả loại hình</option>
              {PROPERTY_TYPE_OPTIONS.map(option => (
                <option key={option} value={option}>{option}</option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label className="block text-2xs font-semibold uppercase text-slate-500">Hình thức</label>
            <select value={propertyFilters.transactionType} onChange={e => setPropertyFilters({ ...propertyFilters, transactionType: e.target.value })} className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200">
              <option value="all">Bán và cho thuê</option>
              {TRANSACTION_TYPE_OPTIONS.map(option => (
                <option key={option} value={option}>{option}</option>
              ))}
            </select>
          </div>
          <div className="col-span-2 space-y-1 sm:col-span-1">
            <label className="block text-2xs font-semibold uppercase text-slate-500">Trạng thái</label>
            <select value={propertyFilters.status} onChange={e => setPropertyFilters({ ...propertyFilters, status: e.target.value })} className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200">
              <option value="visible">Mặc định: đang bán + đã bán (không gồm ẩn)</option>
              <option value="available">Đang bán/cho thuê</option>
              <option value="sold">Đã bán/đã thuê</option>
              <option value="hidden">Chỉ BĐS đã ẩn</option>
              <option value="all">Tất cả trạng thái</option>
            </select>
          </div>
          <div className="col-span-2 space-y-1 sm:col-span-1">
            <label className="block text-2xs font-semibold uppercase text-slate-500">Người đăng</label>
            <select value={propertyFilters.creator} onChange={e => setPropertyFilters({ ...propertyFilters, creator: e.target.value })} className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-200">
              <option value="all">Tất cả</option>
              {propertyCreatorFilterOptions.map(opt => (
                <option key={opt.id} value={opt.id}>{opt.name}</option>
              ))}
            </select>
          </div>
        </div>
        <div className={`flex flex-wrap items-center justify-between gap-2 text-2xs text-slate-500 ${showFilters ? 'mt-3' : 'md:mt-3'}`}>
          <div>
            Đang bán: {propertyStatusCounts.available} · Đã bán: {propertyStatusCounts.sold} · Ẩn: {propertyStatusCounts.hidden} · Hiển thị{' '}
            <span className="font-semibold text-slate-300">{filteredProperties.length}</span> kết quả
            {loading ? ' · đang tải…' : ''}
          </div>
          <button type="button" onClick={() => { setCartScope('all'); setPropertyFilters({ price: 'all', area: 'all', type: 'all', transactionType: 'all', status: 'visible', creator: 'all' }); }} className="hidden rounded-lg border border-slate-800 bg-slate-950 px-3 py-1.5 font-semibold text-slate-300 hover:border-slate-700 md:inline-flex">
            Xóa bộ lọc
          </button>
        </div>
      </div>

      <Suspense fallback={<div className="text-sm text-slate-400 py-8 text-center">Đang tải danh sách BĐS…</div>}>
        <AdminPropertyDirectory
          properties={filteredProperties}
          creatorNameById={propertyCreatorNameById}
          propertyGalleryIndex={propertyGalleryIndex}
          setPropertyGalleryIndex={setPropertyGalleryIndex}
          actionLoading={actionLoading}
          onToggleFeatured={handleTogglePropertyFeatured}
          onEdit={openEditPropertyModal}
          onImageUpload={handlePropertyImageUpload}
          onCopyDescription={prop => {
            navigator.clipboard.writeText(buildPropertyCopyText(prop));
            onNotify('Đã sao chép vào bộ nhớ tạm thành công!', 'success');
          }}
          onToggleSold={handleTogglePropertySold}
          onHide={handleSoftDeleteProperty}
          onRestore={handleRestoreProperty}
          onPreview={prop => setPreviewPropertyId(prop.id)}
          onShareTemplates={prop => setShareTemplatesProperty(prop)}
          onOpenAiContent={onOpenAiContent}
          canManageProperty={canManageProperty}
          onHardDelete={handleHardDeleteProperty}
          canHardDelete={canHardDeleteProperty}
        />
      </Suspense>

      {propertiesTotal > 100 && (
        <PaginationBar
          page={propertiesPage}
          pageSize={100}
          totalItems={propertiesTotal}
          onPageChange={page => {
            void loadProperties(page, searchQuery);
          }}
          variant="dark"
        />
      )}

      <PropertyFormModal
        open={showAddPropertyModal}
        editingProperty={editingProperty}
        newPropertyForm={newPropertyForm}
        setNewPropertyForm={setNewPropertyForm}
        customProjectMode={customProjectMode}
        setCustomProjectMode={setCustomProjectMode}
        draggedGalleryIndex={draggedGalleryIndex}
        setDraggedGalleryIndex={setDraggedGalleryIndex}
        projectCatalogGroups={projectCatalogGroups}
        marketZones={marketZones}
        propertyCreatorNameById={propertyCreatorNameById}
        detectedPropertyHashtags={detectedPropertyHashtags}
        actionLoading={actionLoading}
        onClose={closePropertyModal}
        onSubmit={handleSaveProperty}
        onReorderGallery={reorderGalleryImages}
        onReadImageFiles={readImageFiles}
      />

      <QuickPostModal
        isOpen={showQuickPostModal}
        onClose={() => setShowQuickPostModal(false)}
        onSuccess={() => {
          invalidateCrmModule();
          void loadProperties();
        }}
        onNotify={onNotify}
        projectGroups={projectCatalogGroups}
        marketZones={marketZones}
      />

      {duplicateWarning && (
        <DuplicateWarningModal
          warnings={duplicateWarning.warnings}
          busy={Boolean(actionLoading)}
          onCancel={() => setDuplicateWarning(null)}
          onConfirmDistinct={reason => {
            void submitPropertyPayload(duplicateWarning.payload, {
              confirm_distinct: true,
              distinctness_reason: reason,
            });
          }}
          onSkip={() => {
            void submitPropertyPayload(duplicateWarning.payload, { skip_duplicate_check: true });
          }}
        />
      )}

      <PropertyPreviewModal
        propertyId={previewPropertyId}
        onClose={() => setPreviewPropertyId(null)}
      />

      <ShareTemplatesModal
        propertyId={shareTemplatesProperty?.id || null}
        propertyTitle={shareTemplatesProperty?.title}
        canReview={hasUserPermission(currentUser, 'property.distribute')}
        onClose={() => setShareTemplatesProperty(null)}
        onNotify={onNotify}
      />

      {pendingHardDelete && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-5 shadow-2xl">
            <h3 className="text-base font-bold text-white">Xóa vĩnh viễn bất động sản?</h3>
            <p className="mt-2 text-sm text-slate-300">
              “{pendingHardDelete.title}” sẽ bị xóa khỏi hệ thống và không thể khôi phục.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPendingHardDelete(null)}
                disabled={Boolean(actionLoading)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
              >
                Hủy
              </button>
              <button
                type="button"
                onClick={() => void performHardDelete()}
                disabled={Boolean(actionLoading)}
                className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
              >
                {actionLoading ? 'Đang xóa…' : 'Xóa vĩnh viễn'}
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
