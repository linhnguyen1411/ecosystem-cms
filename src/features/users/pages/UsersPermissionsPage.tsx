import { useCallback, useEffect, useMemo, useState } from 'react';
import { Edit3, RefreshCw, Save, ShieldCheck, Trash2, UserPlus, Users, X } from 'lucide-react';
import { createUser, deleteUser, getUsers, updateUser } from '../../../services/api';
import type { AuthUser, User } from '../../../types';

type Notify = (message: string, type?: 'success' | 'error' | 'info') => void;

type Props = {
  currentUser: AuthUser;
  onNotify: Notify;
  onUsersChanged?: () => void;
};

const inputClass =
  'w-full min-w-0 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs text-white outline-none focus:border-rose-500/60';

const ROLE_OPTIONS = [
  { value: 'member', label: 'Thành viên' },
  { value: 'company', label: 'Quản lý công ty' },
  { value: 'owner', label: 'Chủ hệ thống' },
];

const ROLE_HINTS: Record<string, string> = {
  owner: 'Toàn quyền hệ thống, quản lý người dùng và cấu hình chung.',
  super_admin: 'Toàn quyền quản trị hệ thống và người dùng.',
  company: 'Quản lý thành viên thuộc công ty; xem cấu hình theo quyền được cấp.',
  member: 'Làm việc theo phân quyền được cấp; không quản lý người dùng.',
};

const STATUS_OPTIONS = [
  { value: 'active', label: 'Đang hoạt động' },
  { value: 'inactive', label: 'Tạm khóa' },
];

type UserForm = {
  name: string;
  email: string;
  phone: string;
  password: string;
  role: string;
  status: 'active' | 'inactive';
};

const EMPTY_FORM: UserForm = {
  name: '',
  email: '',
  phone: '',
  password: '',
  role: 'member',
  status: 'active',
};

function roleLabel(user: Pick<User, 'role'> & { roleKey?: string }): string {
  if (user.roleKey === 'super_admin' || user.role === 'super_admin') return 'Quản trị hệ thống';
  return ROLE_OPTIONS.find(option => option.value === user.role)?.label || 'Thành viên';
}

function formatSaigon(value?: string | null): string {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat('vi-VN', {
    timeZone: 'Asia/Saigon',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

function initials(name: string, email?: string): string {
  const source = (name || email || '?').trim();
  const words = source.split(/\s+/).filter(Boolean);
  if (words.length >= 2) return `${words[0][0]}${words[words.length - 1][0]}`.toUpperCase();
  return source.slice(0, 2).toUpperCase();
}

export default function UsersPermissionsPage({ currentUser, onNotify, onUsersChanged }: Props) {
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState<UserForm>(EMPTY_FORM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<UserForm>(EMPTY_FORM);
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all');
  const [search, setSearch] = useState('');

  const isSuper = currentUser.role === 'owner' || currentUser.role === 'super_admin' || currentUser.roleKey === 'super_admin';
  const isCompany = !isSuper && currentUser.role === 'company';
  const canCreate = isSuper || isCompany;

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const rows = await getUsers();
        setUsers(rows);
        onUsersChanged?.();
      } catch (error: any) {
        onNotify(error.message || 'Không tải được danh sách người dùng.', 'error');
      } finally {
        setLoading(false);
      }
    },
    [onNotify, onUsersChanged],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return users.filter(user => {
      if (statusFilter !== 'all' && (user.status || 'active') !== statusFilter) return false;
      if (!needle) return true;
      return `${user.name} ${user.email}`.toLowerCase().includes(needle);
    });
  }, [search, statusFilter, users]);

  const counts = useMemo(
    () => ({
      total: users.length,
      active: users.filter(user => (user.status || 'active') === 'active').length,
      admins: users.filter(user => user.role === 'owner' || user.role === 'company' || user.role === 'super_admin').length,
    }),
    [users],
  );

  const canEditUser = (target: User) => {
    if (isSuper) return true;
    if (isCompany) {
      if (target.id === currentUser.id) return true;
      return target.role === 'member' && (!currentUser.company_id || target.company_id === currentUser.company_id);
    }
    return false;
  };

  const submitCreate = async () => {
    if (!createForm.name.trim() || !createForm.email.trim() || !createForm.password.trim()) {
      onNotify('Cần nhập tên, email và mật khẩu ban đầu.', 'error');
      return;
    }
    setSaving(true);
    try {
      await createUser({
        name: createForm.name.trim(),
        email: createForm.email.trim(),
        phone: createForm.phone.trim(),
        password: createForm.password,
        role: isSuper ? createForm.role : 'member',
        status: createForm.status,
      });
      onNotify('Đã thêm người dùng mới.', 'success');
      setCreateForm(EMPTY_FORM);
      setShowCreate(false);
      await load(true);
    } catch (error: any) {
      onNotify(error.message || 'Không tạo được người dùng.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const startEdit = (user: User) => {
    setEditingId(user.id);
    setEditForm({
      name: user.name || '',
      email: user.email || '',
      phone: user.phone || '',
      password: '',
      role: user.role === 'super_admin' ? 'owner' : user.role || 'member',
      status: user.status === 'inactive' ? 'inactive' : 'active',
    });
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditForm(EMPTY_FORM);
  };

  const submitEdit = async (user: User) => {
    if (!editForm.name.trim() || !editForm.email.trim()) {
      onNotify('Tên và email là bắt buộc.', 'error');
      return;
    }
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        name: editForm.name.trim(),
        email: editForm.email.trim(),
        phone: editForm.phone.trim(),
        status: editForm.status,
      };
      if (isSuper && user.id !== currentUser.id) payload.role = editForm.role;
      if (editForm.password.trim()) payload.password = editForm.password;
      await updateUser(user.id, payload);
      onNotify('Đã cập nhật người dùng.', 'success');
      cancelEdit();
      await load(true);
    } catch (error: any) {
      onNotify(error.message || 'Không cập nhật được người dùng.', 'error');
    } finally {
      setSaving(false);
    }
  };

  const removeUser = async (user: User) => {
    if (user.id === currentUser.id) {
      onNotify('Không thể xóa tài khoản của chính mình.', 'error');
      return;
    }
    if (!window.confirm(`Xóa người dùng "${user.name}"? Hành động này không thể hoàn tác.`)) return;
    setSaving(true);
    try {
      await deleteUser(user.id);
      onNotify('Đã xóa người dùng.', 'success');
      await load(true);
    } catch (error: any) {
      onNotify(error.message || 'Không xóa được người dùng.', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-lg font-bold text-white">
            <Users className="h-5 w-5 shrink-0 text-rose-400" /> Người dùng & quyền
          </h2>
          <p className="text-xs text-slate-400">
            Một nơi quản lý tài khoản, vai trò và trạng thái truy cập CMS dùng chung. Không có ví, gói hay hồ sơ môi giới công khai.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {canCreate && (
            <button
              type="button"
              onClick={() => setShowCreate(v => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white hover:bg-rose-600"
            >
              {showCreate ? <X className="h-3.5 w-3.5" /> : <UserPlus className="h-3.5 w-3.5" />}
              {showCreate ? 'Đóng form' : 'Thêm người dùng'}
            </button>
          )}
          <button
            type="button"
            onClick={() => void load(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-300 hover:text-white"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Tải lại
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Tổng thành viên</p>
          <p className="mt-0.5 text-xl font-bold text-white">{counts.total}</p>
          <p className="text-[10px] text-slate-500">Khớp số tài khoản đang quản lý</p>
        </div>
        <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Đang hoạt động</p>
          <p className="mt-0.5 text-xl font-bold text-emerald-300">{counts.active}</p>
        </div>
        <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Quản trị / quản lý công ty</p>
          <p className="mt-0.5 text-xl font-bold text-rose-300">{counts.admins}</p>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/30 p-3">
        <p className="flex items-center gap-1.5 text-xs font-bold text-white">
          <ShieldCheck className="h-3.5 w-3.5 text-rose-400" /> Phân quyền theo vai trò
        </p>
        <ul className="mt-1.5 grid gap-1 text-[11px] text-slate-400 sm:grid-cols-2 lg:grid-cols-4">
          {ROLE_OPTIONS.map(option => (
            <li key={option.value} className="min-w-0 break-words rounded-lg border border-slate-800 bg-slate-950/40 px-2 py-1.5">
              <span className="font-semibold text-slate-200">{option.label}:</span> {ROLE_HINTS[option.value]}
            </li>
          ))}
        </ul>
      </div>

      {showCreate && canCreate && (
        <div className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3 space-y-2">
          <h3 className="text-sm font-bold text-white">Thêm người dùng</h3>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            <label className={labelClass}>
              Tên
              <input
                className={inputClass}
                value={createForm.name}
                onChange={e => setCreateForm({ ...createForm, name: e.target.value })}
              />
            </label>
            <label className={labelClass}>
              Email
              <input
                className={inputClass}
                type="email"
                value={createForm.email}
                onChange={e => setCreateForm({ ...createForm, email: e.target.value })}
              />
            </label>
            <label className={labelClass}>
              Số điện thoại (không bắt buộc)
              <input
                className={inputClass}
                value={createForm.phone}
                onChange={e => setCreateForm({ ...createForm, phone: e.target.value })}
              />
            </label>
            <label className={labelClass}>
              Mật khẩu ban đầu
              <input
                className={inputClass}
                type="password"
                autoComplete="new-password"
                value={createForm.password}
                onChange={e => setCreateForm({ ...createForm, password: e.target.value })}
              />
            </label>
            <label className={labelClass}>
              Vai trò
              <select
                className={inputClass}
                value={isSuper ? createForm.role : 'member'}
                disabled={!isSuper}
                onChange={e => setCreateForm({ ...createForm, role: e.target.value })}
              >
                {ROLE_OPTIONS.filter(option => isSuper || option.value === 'member').map(option => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>
            <label className={labelClass}>
              Trạng thái
              <select
                className={inputClass}
                value={createForm.status}
                onChange={e => setCreateForm({ ...createForm, status: e.target.value as 'active' | 'inactive' })}
              >
                {STATUS_OPTIONS.map(option => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="flex justify-end">
            <button
              type="button"
              disabled={saving}
              onClick={() => void submitCreate()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-2 text-xs font-bold text-white hover:bg-rose-600 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu…' : 'Lưu người dùng'}
            </button>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <input
          className={`${inputClass} sm:w-64`}
          placeholder="Tìm theo tên hoặc email"
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
        <select
          className={`${inputClass} sm:w-44`}
          value={statusFilter}
          onChange={e => setStatusFilter(e.target.value as 'all' | 'active' | 'inactive')}
        >
          <option value="all">Mọi trạng thái</option>
          {STATUS_OPTIONS.map(option => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
        <span className="text-xs text-slate-500">Hiển thị {filtered.length}/{users.length} tài khoản</span>
      </div>

      {loading && users.length === 0 ? (
        <p className="py-10 text-center text-sm text-slate-400">Đang tải người dùng…</p>
      ) : filtered.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-400">
          Không có tài khoản phù hợp.
        </p>
      ) : (
        <div className="space-y-2">
          {filtered.map(user => {
            const isEditing = editingId === user.id;
            const editable = canEditUser(user);
            const isSelf = user.id === currentUser.id;
            return (
              <div key={user.id} className="min-w-0 rounded-2xl border border-slate-800 bg-slate-900/40 p-3">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex min-w-0 items-start gap-2">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-rose-500/15 text-xs font-bold text-rose-300">
                      {initials(user.name, user.email)}
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="break-words text-sm font-bold text-white">{user.name}</span>
                        {isSelf && (
                          <span className="rounded-full border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">Bạn</span>
                        )}
                        <span className="rounded-full border border-rose-500/30 bg-rose-500/10 px-1.5 py-0.5 text-[10px] font-semibold text-rose-300">
                          {roleLabel(user as User & { roleKey?: string })}
                        </span>
                        <span
                          className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                            (user.status || 'active') === 'active'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : 'bg-slate-700/60 text-slate-400'
                          }`}
                        >
                          {(user.status || 'active') === 'active' ? 'Đang hoạt động' : 'Tạm khóa'}
                        </span>
                      </div>
                      <p className="mt-0.5 break-all text-[11px] text-slate-400">{user.email}</p>
                      <p className="mt-0.5 text-[11px] text-slate-500">
                        {user.phone ? `Điện thoại: ${user.phone} · ` : ''}Tạo lúc {formatSaigon(user.created_at)}
                      </p>
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap gap-1.5">
                    {editable && !isEditing && (
                      <button
                        type="button"
                        onClick={() => startEdit(user)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-200 hover:border-rose-500/40"
                      >
                        <Edit3 className="h-3 w-3" /> Sửa
                      </button>
                    )}
                    {editable && !isSelf && user.role !== 'owner' && (
                      <button
                        type="button"
                        onClick={() => void removeUser(user)}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 px-2 py-1 text-[11px] font-semibold text-rose-300 hover:bg-rose-500/10"
                      >
                        <Trash2 className="h-3 w-3" /> Xóa
                      </button>
                    )}
                    {isEditing && (
                      <button
                        type="button"
                        onClick={cancelEdit}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1 text-[11px] font-semibold text-slate-300"
                      >
                        <X className="h-3 w-3" /> Hủy
                      </button>
                    )}
                  </div>
                </div>

                {isEditing && (
                  <div className="mt-3 grid gap-2 rounded-xl border border-slate-800 bg-slate-950/50 p-3 sm:grid-cols-2 lg:grid-cols-3">
                    <label className={labelClass}>
                      Tên
                      <input className={inputClass} value={editForm.name} onChange={e => setEditForm({ ...editForm, name: e.target.value })} />
                    </label>
                    <label className={labelClass}>
                      Email
                      <input className={inputClass} type="email" value={editForm.email} onChange={e => setEditForm({ ...editForm, email: e.target.value })} />
                    </label>
                    <label className={labelClass}>
                      Số điện thoại
                      <input className={inputClass} value={editForm.phone} onChange={e => setEditForm({ ...editForm, phone: e.target.value })} />
                    </label>
                    <label className={labelClass}>
                      Mật khẩu mới (để trống nếu không đổi)
                      <input
                        className={inputClass}
                        type="password"
                        autoComplete="new-password"
                        value={editForm.password}
                        onChange={e => setEditForm({ ...editForm, password: e.target.value })}
                      />
                    </label>
                    <label className={labelClass}>
                      Vai trò
                      <select
                        className={inputClass}
                        value={editForm.role}
                        disabled={!isSuper || isSelf}
                        onChange={e => setEditForm({ ...editForm, role: e.target.value })}
                      >
                        {ROLE_OPTIONS.map(option => (
                          <option key={option.value} value={option.value}>{option.label}</option>
                        ))}
                      </select>
                    </label>
                    <label className={labelClass}>
                      Trạng thái
                      <select
                        className={inputClass}
                        value={editForm.status}
                        disabled={!isSuper && !isCompany}
                        onChange={e => setEditForm({ ...editForm, status: e.target.value as 'active' | 'inactive' })}
                      >
                        {STATUS_OPTIONS.map(option => (
                          <option key={option.value} value={option.value}>{option.label}</option>
                        ))}
                      </select>
                    </label>
                    <div className="flex justify-end gap-2 sm:col-span-2 lg:col-span-3">
                      <button
                        type="button"
                        onClick={cancelEdit}
                        className="rounded-xl border border-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-300"
                      >
                        Hủy
                      </button>
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => void submitEdit(user)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500 px-3 py-1.5 text-xs font-bold text-white hover:bg-rose-600 disabled:opacity-50"
                      >
                        <Save className="h-3.5 w-3.5" /> {saving ? 'Đang lưu…' : 'Lưu thay đổi'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

const labelClass = 'space-y-1 text-[11px] font-semibold text-slate-400';
