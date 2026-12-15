import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Check,
  Copy,
  Crown,
  DoorOpen,
  Loader2,
  LogIn,
  RefreshCw,
  UserMinus,
  Users,
} from 'lucide-react';
import {
  ensureOwnTeam,
  getMyTeam,
  getTeamDirectory,
  joinTeam,
  leaveTeam,
  removeTeamMember,
  rotateTeamReferralCode,
  updateTeamMemberStatus,
  type TeamDirectoryEntry,
  type UserTeamInfo,
} from '../../../services/api';
import type { AuthUser } from '../../../types';
import MemberAccessGrantPanel from '../components/MemberAccessGrantPanel';

interface Props {
  currentUser: AuthUser;
  onNotify: (message: string, type?: 'success' | 'error' | 'info') => void;
}

const STATUS_LABEL: Record<string, string> = {
  approved: 'Đã duyệt',
  pending: 'Chờ duyệt',
  suspended: 'Tạm dừng',
};

export default function TeamManagementPage({ currentUser, onNotify }: Props) {
  const [teamInfo, setTeamInfo] = useState<UserTeamInfo | null>(null);
  const [directory, setDirectory] = useState<TeamDirectoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState('');
  const [joinCode, setJoinCode] = useState('');
  const [copiedCode, setCopiedCode] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [info, teams] = await Promise.all([
        getMyTeam(),
        getTeamDirectory().catch(() => [] as TeamDirectoryEntry[]),
      ]);
      setTeamInfo(info);
      setDirectory(teams);
    } catch (error: any) {
      onNotify(error?.message || 'Không tải được dữ liệu team.', 'error');
    } finally {
      setLoading(false);
    }
  }, [onNotify]);

  useEffect(() => {
    void load();
  }, [load]);

  const ownedTeam = useMemo(
    () => directory.find(team => team.role === 'lead') || null,
    [directory],
  );

  const joinedTeams = useMemo(
    () => directory.filter(team => team.role !== 'lead'),
    [directory],
  );

  const run = async (key: string, action: () => Promise<unknown>, successMessage: string) => {
    setBusyKey(key);
    try {
      await action();
      onNotify(successMessage, 'success');
      await load();
    } catch (error: any) {
      onNotify(error?.message || 'Thao tác thất bại.', 'error');
    } finally {
      setBusyKey('');
    }
  };

  const handleEnsureTeam = () =>
    run('ensure', async () => {
      await ensureOwnTeam();
    }, 'Team của bạn đã sẵn sàng.');

  const handleCopy = async (code: string) => {
    if (!code) return;
    try {
      await navigator.clipboard.writeText(code);
      setCopiedCode(code);
      window.setTimeout(() => setCopiedCode(''), 1800);
    } catch {
      onNotify('Không copy được mã. Hãy chọn và copy thủ công.', 'error');
    }
  };

  const handleJoin = () =>
    run('join', async () => {
      const code = joinCode.trim();
      if (!code) throw new Error('Vui lòng nhập mã mời.');
      await joinTeam(code);
      setJoinCode('');
    }, 'Đã gửi yêu cầu tham gia team. Vui lòng chờ chủ team duyệt.');

  if (loading) {
    return (
      <div className="flex items-center justify-center rounded-xl border border-slate-800 bg-slate-900/40 p-10 text-sm text-slate-400">
        <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Đang tải dữ liệu team…
      </div>
    );
  }

  return (
    <div className="space-y-4 sm:space-y-6">
      <div>
        <h2 className="text-lg font-bold text-white sm:text-xl">Quản trị team</h2>
        <p className="mt-1 text-xs text-slate-400 sm:text-sm">
          Xin chào {currentUser.name}. Mỗi người có thể là chủ một team và đồng thời là thành viên của nhiều
          team khác. Thành viên trong team thấy được giỏ hàng của nhau.
        </p>
      </div>

      {/* Owned team */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-white sm:text-base">
            <Crown className="h-4 w-4 text-amber-400" /> Team của tôi
          </h3>
          {ownedTeam && (
            <button
              type="button"
              onClick={() => run('rotate', () => rotateTeamReferralCode(), 'Đã tạo mã mời mới cho team.')}
              disabled={busyKey === 'rotate'}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 text-xs font-semibold text-slate-300 hover:border-slate-600 hover:text-white disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busyKey === 'rotate' ? 'animate-spin' : ''}`} /> Đổi mã mời
            </button>
          )}
        </div>

        {!ownedTeam ? (
          <div className="mt-3 flex flex-col gap-2 text-sm text-slate-400 sm:flex-row sm:items-center sm:justify-between">
            <span>Bạn chưa có team riêng để mời thành viên.</span>
            <button
              type="button"
              onClick={handleEnsureTeam}
              disabled={busyKey === 'ensure'}
              className="inline-flex min-h-9 items-center justify-center gap-1.5 rounded-lg bg-rose-600 px-3 text-xs font-bold text-white hover:bg-rose-500 disabled:opacity-50"
            >
              {busyKey === 'ensure' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Users className="h-3.5 w-3.5" />}
              Tạo team của tôi
            </button>
          </div>
        ) : (
          <div className="mt-3 space-y-3">
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
              <span className="text-xs text-slate-400">Mã mời team:</span>
              <code className="rounded bg-slate-800 px-2 py-0.5 font-mono text-sm font-bold tracking-wider text-emerald-300">
                {ownedTeam.referralCode || '—'}
              </code>
              <button
                type="button"
                onClick={() => handleCopy(ownedTeam.referralCode)}
                className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-slate-700 text-slate-400 hover:text-white"
                aria-label="Copy mã mời team"
              >
                {copiedCode === ownedTeam.referralCode ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              </button>
              <span className="text-[11px] text-slate-500">Mã này khác với mã giới thiệu cá nhân của bạn.</span>
            </div>

            <MemberList
              team={ownedTeam}
              busyKey={busyKey}
              onApprove={userId => run(`approve-${userId}`, () => updateTeamMemberStatus(userId, 'approved', ownedTeam.id), 'Đã duyệt thành viên.')}
              onReject={userId => run(`reject-${userId}`, () => removeTeamMember(userId, ownedTeam.id), 'Đã từ chối yêu cầu tham gia.')}
              onRemove={userId => run(`remove-${userId}`, () => removeTeamMember(userId, ownedTeam.id), 'Đã xoá thành viên khỏi team.')}
              canManage
            />
          </div>
        )}
      </section>

      {/* Grant view access to team members */}
      {ownedTeam && <MemberAccessGrantPanel currentUser={currentUser} onNotify={onNotify} />}

      {/* Joined teams */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5">
        <h3 className="flex items-center gap-2 text-sm font-bold text-white sm:text-base">
          <Users className="h-4 w-4 text-sky-400" /> Team đã tham gia
        </h3>
        {joinedTeams.length === 0 ? (
          <p className="mt-2 text-sm text-slate-400">Bạn chưa tham gia team nào khác.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {joinedTeams.map(team => (
              <div key={team.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2">
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold text-slate-200">Team của {team.leadName}</div>
                  <div className="text-[11px] text-slate-500">
                    {STATUS_LABEL[team.status] || team.status} · {team.members.length} thành viên
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => run(`leave-${team.id}`, () => leaveTeam(team.id), 'Đã rời team.')}
                  disabled={busyKey === `leave-${team.id}`}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-rose-900/60 px-2.5 text-xs font-semibold text-rose-300 hover:bg-rose-950/40 disabled:opacity-50"
                >
                  {busyKey === `leave-${team.id}` ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <DoorOpen className="h-3.5 w-3.5" />}
                  Rời team
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Join a team */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 sm:p-5">
        <h3 className="flex items-center gap-2 text-sm font-bold text-white sm:text-base">
          <LogIn className="h-4 w-4 text-emerald-400" /> Tham gia team bằng mã mời
        </h3>
        <p className="mt-1 text-xs text-slate-400">
          Nhập mã mời team (hoặc mã giới thiệu cá nhân của người mời). Yêu cầu sẽ chờ chủ team duyệt.
        </p>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            value={joinCode}
            onChange={event => setJoinCode(event.target.value.toUpperCase())}
            placeholder="VD: TEAM-AB12CD"
            className="min-h-10 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100 uppercase outline-none focus:border-rose-500"
          />
          <button
            type="button"
            onClick={handleJoin}
            disabled={busyKey === 'join'}
            className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-4 text-sm font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {busyKey === 'join' ? <Loader2 className="h-4 w-4 animate-spin" /> : <LogIn className="h-4 w-4" />}
            Gửi yêu cầu
          </button>
        </div>
        {teamInfo?.myReferralCode && (
          <p className="mt-3 text-[11px] text-slate-500">
            Mã giới thiệu cá nhân của bạn: <span className="font-mono text-slate-300">{teamInfo.myReferralCode}</span>
          </p>
        )}
      </section>
    </div>
  );
}

function MemberList({
  team,
  busyKey,
  canManage,
  onApprove,
  onReject,
  onRemove,
}: {
  team: TeamDirectoryEntry;
  busyKey: string;
  canManage?: boolean;
  onApprove: (userId: string) => void;
  onReject: (userId: string) => void;
  onRemove: (userId: string) => void;
}) {
  const pending = team.members.filter(member => member.status === 'pending');
  const approved = team.members.filter(member => member.status !== 'pending');

  if (team.members.length === 0) {
    return (
      <p className="rounded-lg border border-dashed border-slate-800 px-3 py-4 text-center text-xs text-slate-500">
        Chưa có thành viên. Chia sẻ mã mời để mời người tham gia.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {pending.length > 0 && (
        <div>
          <div className="mb-1.5 text-[11px] font-bold uppercase tracking-wide text-amber-400">
            Chờ duyệt ({pending.length})
          </div>
          <div className="space-y-1.5">
            {pending.map(member => (
              <div key={member.userId} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-900/40 bg-amber-950/20 px-3 py-2">
                <span className="truncate text-sm text-slate-200">{member.name}</span>
                {canManage && (
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => onApprove(member.userId)}
                      disabled={busyKey === `approve-${member.userId}`}
                      className="inline-flex min-h-8 items-center gap-1 rounded-md bg-emerald-600 px-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
                    >
                      {busyKey === `approve-${member.userId}` ? <Loader2 className="h-3 w-3 animate-spin" /> : <Check className="h-3 w-3" />}
                      Duyệt
                    </button>
                    <button
                      type="button"
                      onClick={() => onReject(member.userId)}
                      disabled={busyKey === `reject-${member.userId}`}
                      className="inline-flex min-h-8 items-center gap-1 rounded-md border border-rose-900/60 px-2 text-xs font-semibold text-rose-300 hover:bg-rose-950/40 disabled:opacity-50"
                    >
                      Từ chối
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <div>
        <div className="mb-1.5 text-[11px] font-bold uppercase tracking-wide text-slate-500">
          Thành viên ({approved.length})
        </div>
        <div className="space-y-1.5">
          {approved.map(member => (
            <div key={member.userId} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/40 px-3 py-2">
              <div className="flex min-w-0 items-center gap-2">
                {member.avatarUrl ? (
                  <img src={member.avatarUrl} alt={member.name} className="h-7 w-7 rounded-full object-cover" loading="lazy" />
                ) : (
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-slate-800 text-[11px] font-bold text-slate-300">
                    {member.name.slice(0, 1).toUpperCase()}
                  </span>
                )}
                <div className="min-w-0">
                  <div className="truncate text-sm text-slate-200">{member.name}</div>
                  <div className="text-[11px] text-slate-500">{STATUS_LABEL[member.status] || member.status}</div>
                </div>
              </div>
              {canManage && (
                <button
                  type="button"
                  onClick={() => onRemove(member.userId)}
                  disabled={busyKey === `remove-${member.userId}`}
                  className="inline-flex min-h-8 items-center gap-1 rounded-md border border-slate-700 px-2 text-xs font-semibold text-slate-400 hover:border-rose-800 hover:text-rose-300 disabled:opacity-50"
                >
                  {busyKey === `remove-${member.userId}` ? <Loader2 className="h-3 w-3 animate-spin" /> : <UserMinus className="h-3 w-3" />}
                  Xoá
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
