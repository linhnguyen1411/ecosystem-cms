import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Check, Eye, Package, RotateCcw, Search, ShieldCheck, UserRound, Users, X } from 'lucide-react';
import type { AuthUser } from '../../../types';
import {
  bulkMemberPermissions,
  getTeamDirectory,
  getUsers,
  listCustomers,
  listProperties,
  type MemberPermissionCollection,
} from '../../../services/api';
import { fetchInvestorLeads } from '../../../services/investorLeadsApi';
import { formatPrice } from '../../../utils/propertyDisplay';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  currentUser: AuthUser;
  onNotify: Notify;
};

type Grantee = {
  id: string;
  name: string;
  email?: string;
  roleLabel?: string;
};

type ResourceRow = {
  id: string;
  label: string;
  meta?: string;
  ownerId?: string;
  ownerName?: string;
  assignedMemberIds: string[];
};

const COLLECTIONS: Array<{ key: MemberPermissionCollection; label: string; hint: string }> = [
  { key: 'properties', label: 'Giỏ hàng BĐS', hint: 'Tin đăng bất động sản' },
  { key: 'customers', label: 'Khách hàng', hint: 'Hồ sơ CRM' },
  { key: 'leads', label: 'Lead đầu tư', hint: 'Lead thu thập từ website/chiến dịch' },
];

function initials(name: string) {
  const words = (name || '?').trim().split(/\s+/).filter(Boolean);
  if (words.length >= 2) return `${words[0][0]}${words[words.length - 1][0]}`.toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

export default function MemberAccessGrantPanel({ currentUser, onNotify }: Props) {
  const isAdmin =
    currentUser.role === 'owner' ||
    (currentUser.role as string) === 'super_admin' ||
    currentUser.role === 'company';

  const [collection, setCollection] = useState<MemberPermissionCollection>('properties');
  const [grantees, setGrantees] = useState<Grantee[]>([]);
  const [resources, setResources] = useState<ResourceRow[]>([]);
  const [selectedResourceIds, setSelectedResourceIds] = useState<Set<string>>(new Set());
  const [selectedMemberIds, setSelectedMemberIds] = useState<Set<string>>(new Set());
  const [resourceSearch, setResourceSearch] = useState('');
  const [memberSearch, setMemberSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState<'grant' | 'revoke' | null>(null);
  const [directoryNames, setDirectoryNames] = useState<Record<string, string>>({});

  const loadGrantees = useCallback(async () => {
    if (isAdmin) {
      const users = await getUsers();
      setDirectoryNames(Object.fromEntries(users.map(user => [user.id, user.name])));
      return users
        .filter(user => user.role !== 'owner' && (user.role as string) !== 'super_admin')
        .map(user => ({
          id: user.id,
          name: user.name,
          email: user.email,
          roleLabel: user.role === 'company' ? 'Quản trị' : 'Thành viên',
        }));
    }
    const teams = await getTeamDirectory();
    const ledTeam = teams.find(team => team.role === 'lead');
    if (!ledTeam) {
      setDirectoryNames({});
      return [];
    }
    const names: Record<string, string> = {};
    if (ledTeam.leadUserId) names[ledTeam.leadUserId] = ledTeam.leadName;
    for (const member of ledTeam.members) names[member.userId] = member.name;
    setDirectoryNames(names);
    const list: Grantee[] = ledTeam.members
      .filter(member => member.status === 'approved')
      .map(member => ({ id: member.userId, name: member.name, roleLabel: 'Thành viên' }));
    if (ledTeam.leadUserId && ledTeam.leadUserId !== currentUser.id) {
      list.unshift({ id: ledTeam.leadUserId, name: ledTeam.leadName, roleLabel: 'Trưởng team' });
    }
    return list;
  }, [currentUser.id, isAdmin]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    void loadGrantees()
      .catch(() => [] as Grantee[])
      .then(list => {
        if (!cancelled) setGrantees(list.filter(item => item.id !== currentUser.id));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [loadGrantees, currentUser.id]);

  const nameById = useMemo(() => {
    const map = new Map<string, string>(Object.entries(directoryNames));
    for (const grantee of grantees) map.set(grantee.id, grantee.name);
    map.set(currentUser.id, currentUser.name);
    return map;
  }, [grantees, currentUser, directoryNames]);

  const loadResources = useCallback(async () => {
    setLoading(true);
    try {
      if (collection === 'properties') {
        const result = await listProperties({ limit: 100, status: 'all' });
        return result.items.map<ResourceRow>(item => {
          const ownerId = item.created_by_user_id || item.owner_user_id || '';
          return {
            id: item.id,
            label: item.title,
            meta: `${formatPrice(Number(item.price) || 0, item.transaction_type)} · ${item.area} m² · ${item.location}`,
            ownerId,
            ownerName: nameById.get(ownerId),
            assignedMemberIds: item.assigned_member_ids || [],
          };
        });
      }
      if (collection === 'customers') {
        const result = await listCustomers({ limit: 100 });
        return result.items.map<ResourceRow>(item => {
          const ownerId = item.owner_user_id || '';
          return {
            id: item.id,
            label: item.name,
            meta: [item.phone, item.interested_area, item.property_type].filter(Boolean).join(' · '),
            ownerId,
            ownerName: nameById.get(ownerId),
            assignedMemberIds: item.assigned_member_ids || [],
          };
        });
      }
      const leads = await fetchInvestorLeads({ limit: 100 });
      return leads.map<ResourceRow>(item => ({
        id: item.id,
        label: item.name,
        meta: [item.phone, item.city, item.interest_type].filter(Boolean).join(' · '),
        ownerName: undefined,
        assignedMemberIds: item.assigned_member_ids || [],
      }));
    } finally {
      setLoading(false);
    }
  }, [collection, nameById]);

  useEffect(() => {
    setSelectedResourceIds(new Set());
    void loadResources()
      .then(rows => setResources(rows))
      .catch(() => setResources([]));
  }, [loadResources]);

  const filteredResources = useMemo(() => {
    const query = resourceSearch.trim().toLowerCase();
    if (!query) return resources;
    return resources.filter(resource =>
      [resource.label, resource.meta, resource.ownerName].filter(Boolean).join(' ').toLowerCase().includes(query),
    );
  }, [resources, resourceSearch]);

  const filteredGrantees = useMemo(() => {
    const query = memberSearch.trim().toLowerCase();
    if (!query) return grantees;
    return grantees.filter(grantee =>
      [grantee.name, grantee.email].filter(Boolean).join(' ').toLowerCase().includes(query),
    );
  }, [grantees, memberSearch]);

  const toggleResource = (id: string) => {
    setSelectedResourceIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleMember = (id: string) => {
    setSelectedMemberIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const applyAssignment = async (assign: boolean) => {
    if (selectedResourceIds.size === 0) {
      onNotify('Chọn ít nhất một mục tài nguyên.', 'info');
      return;
    }
    if (selectedMemberIds.size === 0) {
      onNotify('Chọn ít nhất một người được cấp quyền.', 'info');
      return;
    }
    setSaving(assign ? 'grant' : 'revoke');
    const resourceIds = Array.from(selectedResourceIds);
    let totalUpdated = 0;
    try {
      for (const memberId of selectedMemberIds) {
        const result = await bulkMemberPermissions({
          member_id: memberId,
          collection,
          assign,
          resource_ids: resourceIds,
        });
        totalUpdated += result.updated;
        const updatedMap = new Map(result.items.map(item => [item.id, item.assigned_member_ids || []]));
        setResources(prev =>
          prev.map(resource =>
            updatedMap.has(resource.id)
              ? { ...resource, assignedMemberIds: updatedMap.get(resource.id) || [] }
              : resource,
          ),
        );
      }
      onNotify(
        totalUpdated > 0
          ? `${assign ? 'Đã cấp' : 'Đã thu hồi'} quyền xem cho ${totalUpdated} lượt.`
          : assign
            ? 'Các mục đã được cấp quyền trước đó.'
            : 'Không có quyền nào cần thu hồi.',
        totalUpdated > 0 ? 'success' : 'info',
      );
    } catch (error) {
      onNotify(error instanceof Error ? error.message : 'Không thể cập nhật quyền.', 'error');
    } finally {
      setSaving(null);
    }
  };

  const activeCollection = COLLECTIONS.find(item => item.key === collection) || COLLECTIONS[0];

  return (
    <div className="space-y-4 rounded-2xl border border-slate-900 bg-slate-900/40 p-4 sm:p-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-white">
            <ShieldCheck className="h-4 w-4 text-rose-500" />
            Cấp quyền xem tài nguyên
          </h3>
          <p className="mt-1 text-2xs text-slate-500">
            Người được cấp chỉ có quyền <span className="font-semibold text-slate-300">xem</span>. Chỉ chủ giỏ hàng
            hoặc admin mới được thêm/sửa/xoá.
          </p>
        </div>
        <div className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 p-1">
          {COLLECTIONS.map(item => (
            <button
              key={item.key}
              type="button"
              onClick={() => setCollection(item.key)}
              className={`rounded-md px-3 py-1.5 text-2xs font-bold transition-colors ${
                collection === item.key ? 'bg-rose-600 text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Resources */}
        <div className="overflow-hidden rounded-xl border border-slate-900 bg-slate-950/60">
          <div className="flex items-center justify-between gap-2 border-b border-slate-900 px-3 py-2.5">
            <div className="flex items-center gap-1.5 text-xs font-bold text-white">
              <Package className="h-3.5 w-3.5 text-rose-400" />
              {activeCollection.label}
              <span className="text-2xs font-normal text-slate-500">({filteredResources.length})</span>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() =>
                  setSelectedResourceIds(
                    new Set(filteredResources.map(resource => resource.id)),
                  )
                }
                className="rounded-md border border-slate-800 px-2 py-1 text-2xs font-bold text-slate-300 hover:bg-slate-900"
              >
                Chọn hết
              </button>
              <button
                type="button"
                onClick={() => setSelectedResourceIds(new Set())}
                className="rounded-md border border-slate-800 px-2 py-1 text-2xs text-slate-400 hover:bg-slate-900"
              >
                Bỏ chọn
              </button>
            </div>
          </div>
          <div className="border-b border-slate-900 px-3 py-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
              <input
                value={resourceSearch}
                onChange={event => setResourceSearch(event.target.value)}
                placeholder={`Tìm ${activeCollection.label.toLowerCase()}...`}
                className="w-full rounded-lg border border-slate-800 bg-slate-950 py-2 pl-8 pr-8 text-xs text-slate-200 outline-none focus:border-rose-500"
              />
              {resourceSearch && (
                <button
                  type="button"
                  onClick={() => setResourceSearch('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
          <div className="max-h-80 divide-y divide-slate-900 overflow-y-auto app-scroll">
            {loading ? (
              <div className="p-4 text-center text-xs text-slate-500">Đang tải…</div>
            ) : filteredResources.length === 0 ? (
              <div className="p-4 text-center text-xs text-slate-500">Không có mục nào.</div>
            ) : (
              filteredResources.map(resource => {
                const selected = selectedResourceIds.has(resource.id);
                return (
                  <button
                    key={resource.id}
                    type="button"
                    onClick={() => toggleResource(resource.id)}
                    className={`flex w-full items-start gap-2.5 px-3 py-2.5 text-left transition-colors ${
                      selected ? 'bg-rose-950/30' : 'hover:bg-slate-900/60'
                    }`}
                  >
                    <span
                      className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
                        selected
                          ? 'border-rose-500 bg-rose-600 text-white'
                          : 'border-slate-700 bg-slate-950 text-transparent'
                      }`}
                    >
                      <Check className="h-3 w-3" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-xs font-semibold text-slate-200">{resource.label}</span>
                      {resource.meta && (
                        <span className="mt-0.5 block truncate text-2xs text-slate-500">{resource.meta}</span>
                      )}
                      <span className="mt-1 flex flex-wrap items-center gap-1.5 text-2xs">
                        {resource.ownerId === currentUser.id ? (
                          <span className="inline-flex items-center gap-1 rounded border border-rose-900/60 bg-rose-950/30 px-1.5 py-0.5 font-semibold text-rose-200">
                            <UserRound className="h-3 w-3" />
                            Giỏ của bạn
                          </span>
                        ) : resource.ownerId ? (
                          <span className="inline-flex items-center gap-1 rounded border border-slate-800 bg-slate-950 px-1.5 py-0.5 text-slate-300">
                            <UserRound className="h-3 w-3 text-rose-400" />
                            Đăng bởi {resource.ownerName || 'Người dùng khác'}
                          </span>
                        ) : null}
                        <span className="inline-flex items-center gap-1 rounded border border-slate-800 bg-slate-950 px-1.5 py-0.5 text-slate-400">
                          <Eye className="h-3 w-3" />
                          {resource.assignedMemberIds.filter(id => id !== resource.ownerId).length} người được xem
                        </span>
                      </span>
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Grantees */}
        <div className="overflow-hidden rounded-xl border border-slate-900 bg-slate-950/60">
          <div className="flex items-center justify-between gap-2 border-b border-slate-900 px-3 py-2.5">
            <div className="flex items-center gap-1.5 text-xs font-bold text-white">
              <Users className="h-3.5 w-3.5 text-rose-400" />
              Người được cấp quyền
              <span className="text-2xs font-normal text-slate-500">({filteredGrantees.length})</span>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setSelectedMemberIds(new Set(filteredGrantees.map(grantee => grantee.id)))}
                className="rounded-md border border-slate-800 px-2 py-1 text-2xs font-bold text-slate-300 hover:bg-slate-900"
              >
                Chọn hết
              </button>
              <button
                type="button"
                onClick={() => setSelectedMemberIds(new Set())}
                className="rounded-md border border-slate-800 px-2 py-1 text-2xs text-slate-400 hover:bg-slate-900"
              >
                Bỏ chọn
              </button>
            </div>
          </div>
          <div className="border-b border-slate-900 px-3 py-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
              <input
                value={memberSearch}
                onChange={event => setMemberSearch(event.target.value)}
                placeholder="Tìm thành viên..."
                className="w-full rounded-lg border border-slate-800 bg-slate-950 py-2 pl-8 pr-8 text-xs text-slate-200 outline-none focus:border-rose-500"
              />
              {memberSearch && (
                <button
                  type="button"
                  onClick={() => setMemberSearch('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
          <div className="max-h-80 divide-y divide-slate-900 overflow-y-auto app-scroll">
            {filteredGrantees.length === 0 ? (
              <div className="p-4 text-center text-xs text-slate-500">
                {isAdmin ? 'Chưa có member nào.' : 'Bạn chưa có thành viên nào được duyệt trong team.'}
              </div>
            ) : (
              filteredGrantees.map(grantee => {
                const selected = selectedMemberIds.has(grantee.id);
                return (
                  <button
                    key={grantee.id}
                    type="button"
                    onClick={() => toggleMember(grantee.id)}
                    className={`flex w-full items-center gap-2.5 px-3 py-2.5 text-left transition-colors ${
                      selected ? 'bg-rose-950/30' : 'hover:bg-slate-900/60'
                    }`}
                  >
                    <span
                      className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
                        selected
                          ? 'border-rose-500 bg-rose-600 text-white'
                          : 'border-slate-700 bg-slate-950 text-transparent'
                      }`}
                    >
                      <Check className="h-3 w-3" />
                    </span>
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-800 text-2xs font-bold text-slate-200">
                      {initials(grantee.name)}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-xs font-semibold text-slate-200">{grantee.name}</span>
                      <span className="block truncate text-2xs text-slate-500">
                        {grantee.email || grantee.roleLabel || 'Thành viên'}
                      </span>
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-2 border-t border-slate-900 pt-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="text-2xs text-slate-400">
          Đã chọn <span className="font-bold text-slate-200">{selectedResourceIds.size}</span> tài nguyên và{' '}
          <span className="font-bold text-slate-200">{selectedMemberIds.size}</span> người.
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void applyAssignment(true)}
            disabled={saving !== null}
            className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl bg-rose-600 px-4 text-xs font-bold text-white transition-all hover:bg-rose-500 disabled:opacity-50"
          >
            <Eye className="h-4 w-4" />
            {saving === 'grant' ? 'Đang cấp…' : 'Cấp quyền xem'}
          </button>
          <button
            type="button"
            onClick={() => void applyAssignment(false)}
            disabled={saving !== null}
            className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-4 text-xs font-bold text-slate-300 transition-all hover:bg-slate-800 disabled:opacity-50"
          >
            <RotateCcw className="h-4 w-4" />
            {saving === 'revoke' ? 'Đang thu hồi…' : 'Thu hồi quyền'}
          </button>
        </div>
      </div>
    </div>
  );
}
