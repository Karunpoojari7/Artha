import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../core/auth_controller.dart';
import '../core/theme.dart';
import 'connections_consents_screen.dart';

class SecuritySettingsScreen extends StatefulWidget {
  final AuthController auth;
  final bool mandatoryEnrollmentGate;

  const SecuritySettingsScreen({
    super.key,
    required this.auth,
    this.mandatoryEnrollmentGate = false,
  });

  @override
  State<SecuritySettingsScreen> createState() => _SecuritySettingsScreenState();
}

class _SecuritySettingsScreenState extends State<SecuritySettingsScreen> {
  bool _loading = true;
  bool _busy = false;
  String? _error;
  String? _notice;

  List<PasskeySummary> _passkeys = const <PasskeySummary>[];
  TotpStatus? _totpStatus;
  TotpEnrollmentStart? _pendingTotp;
  RecoveryCodesStatus? _recoveryStatus;
  RecoveryCodesGenerated? _newRecoveryCodes;
  List<Map<String, dynamic>> _sessions = const <Map<String, dynamic>>[];

  final _totpConfirmCtrl = TextEditingController();
  final _passkeyNameCtrl = TextEditingController(text: 'ARTHA Android Passkey');

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  @override
  void dispose() {
    _totpConfirmCtrl.dispose();
    _passkeyNameCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.auth.listPasskeys(),
        widget.auth.getTotpStatus(),
        widget.auth.getRecoveryCodesStatus(),
        widget.auth.listSessions(),
      ]);
      if (!mounted) return;
      setState(() {
        _passkeys = results[0] as List<PasskeySummary>;
        _totpStatus = results[1] as TotpStatus;
        _recoveryStatus = results[2] as RecoveryCodesStatus;
        _sessions = results[3] as List<Map<String, dynamic>>;
      });
    } catch (e) {
      if (mounted) {
        setState(() => _error = mapMobileAuthError(e));
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<({String? password, String? totpCode})?> _promptReauth({
    required String title,
    required String subtitle,
  }) async {
    final pwCtrl = TextEditingController();
    final totpCtrl = TextEditingController();
    final result = await showDialog<({String? password, String? totpCode})>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(subtitle, style: Theme.of(ctx).textTheme.bodySmall),
            const SizedBox(height: 12),
            TextField(
              controller: pwCtrl,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: 'Current Password (optional if using TOTP)',
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: totpCtrl,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(
                labelText: 'Or 6-digit Authenticator Code',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () {
              Navigator.of(ctx).pop((
                password: pwCtrl.text.isNotEmpty ? pwCtrl.text : null,
                totpCode:
                    totpCtrl.text.trim().isNotEmpty ? totpCtrl.text.trim() : null,
              ));
            },
            child: const Text('Continue'),
          ),
        ],
      ),
    );
    pwCtrl.dispose();
    totpCtrl.dispose();
    return result;
  }

  Future<void> _registerPasskey() async {
    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    try {
      final created = await widget.auth.registerPasskey(
        deviceName: _passkeyNameCtrl.text.trim(),
      );
      await _loadAll();
      if (mounted) {
        setState(() {
          _notice =
              'Passkey "${created.deviceName ?? 'Passkey'}" registered successfully.';
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _renamePasskey(PasskeySummary pk) async {
    final ctrl = TextEditingController(text: pk.deviceName ?? '');
    final newName = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Rename Passkey'),
        content: TextField(
          controller: ctrl,
          decoration: const InputDecoration(labelText: 'Device Name'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(ctrl.text.trim()),
            child: const Text('Save'),
          ),
        ],
      ),
    );
    ctrl.dispose();
    if (newName == null || newName.isEmpty) return;

    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.auth.renamePasskey(pk.id, newName);
      await _loadAll();
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _revokePasskey(PasskeySummary pk) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Revoke Passkey'),
        content: Text(
          'Revoke "${pk.deviceName ?? pk.credentialId}"? You will no longer be able to sign in with it.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: ArthaColors.danger),
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Revoke'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.auth.revokePasskey(pk.id);
      await _loadAll();
      if (mounted) setState(() => _notice = 'Passkey revoked.');
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _startTotp() async {
    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    try {
      final started = await widget.auth.startTotpEnrollment();
      if (mounted) {
        setState(() {
          _pendingTotp = started;
          _totpConfirmCtrl.clear();
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _confirmTotp() async {
    final code = _totpConfirmCtrl.text.trim();
    if (code.length < 6) {
      setState(() => _error = 'Enter the 6-digit code from your authenticator app.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.auth.confirmTotpEnrollment(code);
      if (mounted) {
        setState(() {
          _pendingTotp = null;
          _totpConfirmCtrl.clear();
          _notice = 'Authenticator app (TOTP) enabled.';
        });
      }
      await _loadAll();
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _resetTotp() async {
    final reauth = await _promptReauth(
      title: 'Reset Authenticator App',
      subtitle: 'Verify your current password or active TOTP code to rotate your secret.',
    );
    if (reauth == null) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final started = await widget.auth.resetTotp(
        currentPassword: reauth.password,
        totpCode: reauth.totpCode,
      );
      if (mounted) {
        setState(() {
          _pendingTotp = started;
          _totpConfirmCtrl.clear();
          _notice = 'Scan the new QR code and confirm with a 6-digit code.';
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _disableTotp() async {
    final reauth = await _promptReauth(
      title: 'Disable Authenticator App',
      subtitle: 'Verify your current password or active TOTP code.',
    );
    if (reauth == null) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.auth.disableTotp(
        currentPassword: reauth.password,
        totpCode: reauth.totpCode,
      );
      await _loadAll();
      if (mounted) setState(() => _notice = 'Authenticator app disabled.');
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _generateOrRegenerateRecoveryCodes({required bool regenerate}) async {
    ({String? password, String? totpCode})? reauth;
    if (regenerate) {
      reauth = await _promptReauth(
        title: 'Regenerate Recovery Codes',
        subtitle:
            'This invalidates all previous unused recovery codes. Confirm with password or TOTP.',
      );
      if (reauth == null) return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final generated = regenerate
          ? await widget.auth.regenerateRecoveryCodes(
              currentPassword: reauth?.password,
              totpCode: reauth?.totpCode,
            )
          : await widget.auth.generateRecoveryCodes();
      await _loadAll();
      if (mounted) {
        setState(() {
          _newRecoveryCodes = generated;
          _notice =
              'Generated ${generated.count} single-use recovery codes. Save them securely now.';
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = mapMobileAuthError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.auth.user;
    final posture = widget.auth.posture;

    return Scaffold(
      appBar: AppBar(
        automaticallyImplyLeading: !widget.mandatoryEnrollmentGate,
        title: const Text('Security & MFA Settings'),
        actions: [
          if (widget.mandatoryEnrollmentGate)
            IconButton(
              tooltip: 'Sign out',
              icon: const Icon(Icons.logout_outlined),
              onPressed: () => widget.auth.logout(),
            )
          else
            IconButton(
              tooltip: 'Refresh',
              icon: const Icon(Icons.refresh),
              onPressed: _busy ? null : _loadAll,
            ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                if (widget.mandatoryEnrollmentGate) ...[
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: ArthaColors.warning.withValues(alpha: 0.10),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(
                        color: ArthaColors.warning.withValues(alpha: 0.45),
                      ),
                    ),
                    child: const Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(Icons.shield_outlined, color: ArthaColors.warning),
                        SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            'Mandatory MFA Enrollment Required: Analyst and administrator accounts must enroll a Passkey or Authenticator App before accessing investigations.',
                            style: TextStyle(
                              color: ArthaColors.textPrimary,
                              fontWeight: FontWeight.w600,
                              fontSize: 13,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                ],
                if (_error != null) ...[
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: ArthaColors.danger.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: ArthaColors.danger.withValues(alpha: 0.35),
                      ),
                    ),
                    child: Text(
                      _error!,
                      style: const TextStyle(color: ArthaColors.danger),
                    ),
                  ),
                  const SizedBox(height: 12),
                ],
                if (_notice != null) ...[
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: ArthaColors.success.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: ArthaColors.success.withValues(alpha: 0.35),
                      ),
                    ),
                    child: Text(
                      _notice!,
                      style: const TextStyle(color: ArthaColors.success),
                    ),
                  ),
                  const SizedBox(height: 12),
                ],
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Authentication Posture',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Account: ${user?.email ?? user?.phone ?? user?.id ?? ''} (${user?.role.toUpperCase() ?? ''})',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'MFA Verified: ${posture.mfaVerified ? 'Yes' : 'No'} • Level: ${posture.mfaLevel} • AMR: ${posture.amr.isEmpty ? 'none' : posture.amr.join(', ')}',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                // 1. Passkeys
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.fingerprint, color: ArthaColors.primary),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Passkeys (Primary)',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Hardware-backed FIDO2/WebAuthn sign-in tied to your ARTHA domain (separate from local device biometric/screen lock).',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _passkeyNameCtrl,
                          decoration: const InputDecoration(
                            labelText: 'New Passkey Label',
                            prefixIcon: Icon(Icons.devices_outlined),
                          ),
                        ),
                        const SizedBox(height: 10),
                        ElevatedButton.icon(
                          onPressed: _busy ? null : _registerPasskey,
                          icon: const Icon(Icons.add_moderator_outlined),
                          label: const Text('Register Passkey on This Device'),
                        ),
                        const SizedBox(height: 12),
                        if (_passkeys.isEmpty)
                          const Text(
                            'No passkeys registered yet.',
                            style: TextStyle(color: ArthaColors.textSecondary),
                          )
                        else
                          ..._passkeys.map(
                            (pk) => ListTile(
                              contentPadding: EdgeInsets.zero,
                              leading: const Icon(Icons.key_outlined),
                              title: Text(pk.deviceName ?? 'Passkey'),
                              subtitle: Text(
                                'Sign count: ${pk.signCount} • ${pk.backupState ? 'Synced' : 'Device-bound'}',
                              ),
                              trailing: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  IconButton(
                                    tooltip: 'Rename',
                                    icon: const Icon(Icons.edit_outlined),
                                    onPressed: _busy ? null : () => _renamePasskey(pk),
                                  ),
                                  IconButton(
                                    tooltip: 'Revoke',
                                    icon: const Icon(
                                      Icons.delete_outline,
                                      color: ArthaColors.danger,
                                    ),
                                    onPressed: _busy ? null : () => _revokePasskey(pk),
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                // 2. Authenticator App (TOTP)
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            const Icon(
                              Icons.phonelink_lock_outlined,
                              color: ArthaColors.primary,
                            ),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Authenticator App (TOTP Backup)',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                            ),
                            Chip(
                              label: Text(
                                _totpStatus?.enabled == true ? 'Enabled' : 'Off',
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        if (_pendingTotp != null) ...[
                          Center(
                            child: Container(
                              padding: const EdgeInsets.all(10),
                              color: Colors.white,
                              child: QrImageView(
                                data: _pendingTotp!.provisioningUri,
                                size: 170,
                              ),
                            ),
                          ),
                          const SizedBox(height: 8),
                          SelectableText(
                            'Manual Setup Key: ${_pendingTotp!.manualEntryKey}',
                            style: const TextStyle(
                              fontWeight: FontWeight.w600,
                              fontSize: 13,
                            ),
                            textAlign: TextAlign.center,
                          ),
                          const SizedBox(height: 10),
                          TextField(
                            controller: _totpConfirmCtrl,
                            keyboardType: TextInputType.number,
                            decoration: const InputDecoration(
                              labelText: 'Enter 6-digit confirmation code',
                            ),
                          ),
                          const SizedBox(height: 10),
                          ElevatedButton(
                            onPressed: _busy ? null : _confirmTotp,
                            child: const Text('Confirm & Enable TOTP'),
                          ),
                        ] else if (_totpStatus?.enabled == true) ...[
                          Text(
                            'Verified at: ${_totpStatus?.verifiedAt ?? 'Active'}',
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: OutlinedButton(
                                  onPressed: _busy ? null : _resetTotp,
                                  child: const Text('Reset TOTP'),
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: OutlinedButton(
                                  onPressed: _busy ? null : _disableTotp,
                                  style: OutlinedButton.styleFrom(
                                    foregroundColor: ArthaColors.danger,
                                  ),
                                  child: const Text('Disable TOTP'),
                                ),
                              ),
                            ],
                          ),
                        ] else ...[
                          ElevatedButton.icon(
                            onPressed: _busy ? null : _startTotp,
                            icon: const Icon(Icons.qr_code_2),
                            label: const Text('Set Up Authenticator App'),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                // 3. Recovery Codes
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.restore_outlined, color: ArthaColors.primary),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Single-Use Recovery Codes',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                            ),
                            Text(
                              '${_recoveryStatus?.remainingCount ?? 0} left',
                              style: const TextStyle(fontWeight: FontWeight.w700),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Use a single-use recovery code if you lose your passkey or authenticator device.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        const SizedBox(height: 12),
                        if (_newRecoveryCodes != null) ...[
                          Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: ArthaColors.background,
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(color: ArthaColors.border),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                const Text(
                                  'Shown once — store these codes offline:',
                                  style: TextStyle(fontWeight: FontWeight.w700),
                                ),
                                const SizedBox(height: 8),
                                SelectableText(
                                  _newRecoveryCodes!.codes.join('\n'),
                                  style: const TextStyle(
                                    fontFamily: 'monospace',
                                    fontSize: 13,
                                  ),
                                ),
                                const SizedBox(height: 10),
                                Row(
                                  children: [
                                    Expanded(
                                      child: OutlinedButton.icon(
                                        onPressed: () {
                                          Clipboard.setData(
                                            ClipboardData(
                                              text: _newRecoveryCodes!.codes
                                                  .join('\n'),
                                            ),
                                          );
                                          setState(() => _notice =
                                              'Recovery codes copied to clipboard.');
                                        },
                                        icon: const Icon(Icons.copy, size: 16),
                                        label: const Text('Copy All'),
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Expanded(
                                      child: ElevatedButton(
                                        onPressed: () => setState(
                                            () => _newRecoveryCodes = null),
                                        child: const Text('Done'),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        ] else
                          ElevatedButton.icon(
                            onPressed: _busy
                                ? null
                                : () => _generateOrRegenerateRecoveryCodes(
                                      regenerate:
                                          (_recoveryStatus?.remainingCount ?? 0) >
                                              0,
                                    ),
                            icon: const Icon(Icons.generating_tokens_outlined),
                            label: Text(
                              (_recoveryStatus?.remainingCount ?? 0) > 0
                                  ? 'Regenerate Recovery Codes'
                                  : 'Generate Recovery Codes',
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              'Active Sessions',
                              style: Theme.of(context)
                                  .textTheme
                                  .titleMedium
                                  ?.copyWith(fontWeight: FontWeight.w700),
                            ),
                            IconButton(
                              tooltip: 'Refresh sessions',
                              onPressed: _busy ? null : _loadAll,
                              icon: const Icon(Icons.refresh, size: 20),
                            ),
                          ],
                        ),
                        const SizedBox(height: 4),
                        Text(
                          'Manage signed-in devices and revoke active refresh sessions.',
                          style: Theme.of(context)
                              .textTheme
                              .bodySmall
                              ?.copyWith(color: ArthaColors.textSecondary),
                        ),
                        const SizedBox(height: 10),
                        if (_sessions.where((s) => s['revoked_at'] == null).isEmpty)
                          const Text('No active sessions found.')
                        else
                          ..._sessions
                              .where((s) => s['revoked_at'] == null)
                              .map((session) {
                            final id = (session['id'] ?? '').toString();
                            final device = (session['device_name'] ??
                                    session['platform'] ??
                                    'ARTHA Session')
                                .toString();
                            final lastUsed = (session['last_used_at'] ??
                                    session['created_at'] ??
                                    '')
                                .toString();
                            return ListTile(
                              contentPadding: EdgeInsets.zero,
                              leading: const Icon(Icons.devices_outlined,
                                  color: ArthaColors.primary),
                              title: Text(device),
                              subtitle: Text(
                                lastUsed.isEmpty
                                    ? 'Session ${id.substring(0, id.length > 8 ? 8 : id.length)}'
                                    : 'Last active: $lastUsed',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                              trailing: TextButton(
                                onPressed: _busy
                                    ? null
                                    : () async {
                                        setState(() {
                                          _busy = true;
                                          _error = null;
                                          _notice = null;
                                        });
                                        try {
                                          await widget.auth.revokeSession(id);
                                          await _loadAll();
                                          if (mounted) {
                                            setState(() => _notice =
                                                'Session revoked.');
                                          }
                                        } catch (e) {
                                          if (mounted) {
                                            setState(() => _error =
                                                mapMobileAuthError(e));
                                          }
                                        } finally {
                                          if (mounted) {
                                            setState(() => _busy = false);
                                          }
                                        }
                                      },
                                child: const Text(
                                  'Revoke',
                                  style: TextStyle(color: ArthaColors.danger),
                                ),
                              ),
                            );
                          }),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.account_balance_outlined,
                        color: ArthaColors.primary),
                    title: const Text(
                      'Connections & Consents',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                    subtitle: const Text(
                      'Manage ARTHA CONNECT sources and data-access consents.',
                    ),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) =>
                              ConnectionsConsentsScreen(auth: widget.auth),
                        ),
                      );
                    },
                  ),
                ),
              ],
            ),
    );
  }
}
