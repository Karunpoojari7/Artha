import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/auth_controller.dart';
import '../core/theme.dart';
import '../widgets/artha_widgets.dart';

class ConnectionsConsentsScreen extends StatefulWidget {
  final AuthController auth;
  const ConnectionsConsentsScreen({super.key, required this.auth});

  @override
  State<ConnectionsConsentsScreen> createState() =>
      _ConnectionsConsentsScreenState();
}

class _ConnectionsConsentsScreenState extends State<ConnectionsConsentsScreen> {
  bool _loading = true;
  bool _busy = false;
  String? _error;
  bool _consentRevoked403 = false;
  String? _notice;

  List<Map<String, dynamic>> _connections = const [];
  List<Map<String, dynamic>> _consents = const [];
  List<Map<String, dynamic>> _providers = const [];

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  Future<void> _loadAll() async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    setState(() {
      _loading = true;
      _error = null;
      _consentRevoked403 = false;
    });
    try {
      final results = await Future.wait([
        widget.auth.api.request('/connections', token: token),
        widget.auth.api.request('/consents', token: token),
        widget.auth.api
            .request('/connections/providers', token: token)
            .catchError((_) => const <dynamic>[]),
      ]);
      if (!mounted) return;
      setState(() {
        _connections = ((results[0] as List<dynamic>?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .toList();
        _consents = ((results[1] as List<dynamic>?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .toList();
        _providers = ((results[2] as List<dynamic>?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .toList();
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _consentRevoked403 = e.statusCode == 403;
        _error = e.statusCode == 403
            ? 'Consent required or revoked (HTTP 403). Active consent is needed for transaction access and Model 2 behavioural baseline checks.'
            : e.message;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _revokeConsent(String consentId) async {
    final ok = await confirmActionDialog(
      context,
      title: 'Revoke Data Consent',
      body:
          'Revoking this consent stops transaction ingestion and Model 2 behavioural anomaly analysis for this scope. You can grant a new consent later.',
      confirmLabel: 'Revoke Consent',
    );
    if (!ok) return;

    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    try {
      await widget.auth.api.request(
        '/consents/$consentId/revoke',
        method: 'POST',
        token: widget.auth.accessToken,
      );
      await _loadAll();
      if (mounted) {
        setState(() => _notice = 'Consent revoked.');
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _consentRevoked403 = e.statusCode == 403;
          _error = e.message;
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _disconnectConnection(String connectionId) async {
    final ok = await confirmActionDialog(
      context,
      title: 'Disconnect Source',
      body:
          'Disconnect this account source? Existing historical records remain subject to retention rules, and new syncing will stop.',
      confirmLabel: 'Disconnect',
    );
    if (!ok) return;

    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    try {
      await widget.auth.api.request(
        '/connections/$connectionId',
        method: 'DELETE',
        token: widget.auth.accessToken,
      );
      await _loadAll();
      if (mounted) {
        setState(() => _notice = 'Connection disconnected.');
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _consentRevoked403 = e.statusCode == 403;
          _error = e.message;
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Color _statusColor(String status) {
    switch (status.toLowerCase()) {
      case 'active':
      case 'fresh':
        return ArthaColors.success;
      case 'revoked':
      case 'disconnected':
      case 'expired':
        return ArthaColors.danger;
      default:
        return ArthaColors.warning;
    }
  }

  Widget _statusChip(String label) {
    final color = _statusColor(label);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withValues(alpha: 0.35)),
      ),
      child: Text(
        label.toUpperCase(),
        style: TextStyle(
          fontSize: 10,
          fontWeight: FontWeight.w800,
          color: color,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Connections & Consents'),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            onPressed: _busy ? null : _loadAll,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _loadAll,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: const Color(0xFFEEF5FF),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: ArthaColors.border),
                    ),
                    child: const Text(
                      'ARTHA CONNECT enforces explicit user consent for transaction access and Model 2 behavioural baselines. Statistical deviations are never confirmed fraud, and NORMAL status is not a guarantee of safety.',
                      style: TextStyle(
                        fontSize: 12,
                        color: ArthaColors.navy,
                      ),
                    ),
                  ),
                  if (_notice != null) ...[
                    const SizedBox(height: 12),
                    Card(
                      color: const Color(0xFFE8F8F2),
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Text(
                          _notice!,
                          style: const TextStyle(
                            color: ArthaColors.success,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    ),
                  ],
                  if (_error != null) ...[
                    const SizedBox(height: 12),
                    Card(
                      color: const Color(0xFFFDF0F1),
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              _consentRevoked403
                                  ? 'Consent Revoked / Access Restricted (403)'
                                  : 'Unable to load CONNECT data',
                              style: const TextStyle(
                                color: ArthaColors.danger,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Text(
                              _error!,
                              style: const TextStyle(fontSize: 12),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 16),
                  Text(
                    'Active & Past Consents',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 8),
                  if (_consents.isEmpty)
                    const Card(
                      child: Padding(
                        padding: EdgeInsets.all(16),
                        child: Text(
                          'No data consents recorded yet.',
                          style: TextStyle(color: ArthaColors.textSecondary),
                        ),
                      ),
                    )
                  else
                    ..._consents.map((c) {
                      final id = (c['id'] ?? '').toString();
                      final purpose = (c['purpose'] ?? 'transactions').toString();
                      final provider = (c['provider_id'] ?? '').toString();
                      final status = (c['status'] ?? 'unknown').toString();
                      final isActive = status.toLowerCase() == 'active';
                      return Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        child: ListTile(
                          title: Row(
                            children: [
                              Expanded(
                                child: Text(
                                  purpose,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                              _statusChip(status),
                            ],
                          ),
                          subtitle: Padding(
                            padding: const EdgeInsets.only(top: 4),
                            child: Text(
                              'Provider: $provider${c['expires_at'] != null ? ' · Expires: ${c['expires_at']}' : ''}',
                              style: const TextStyle(fontSize: 12),
                            ),
                          ),
                          trailing: isActive
                              ? TextButton(
                                  onPressed:
                                      _busy ? null : () => _revokeConsent(id),
                                  child: const Text(
                                    'Revoke',
                                    style: TextStyle(color: ArthaColors.danger),
                                  ),
                                )
                              : null,
                        ),
                      );
                    }),
                  const SizedBox(height: 16),
                  Text(
                    'Connected Sources',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 8),
                  if (_connections.isEmpty)
                    const Card(
                      child: Padding(
                        padding: EdgeInsets.all(16),
                        child: Text(
                          'No connected account sources yet.',
                          style: TextStyle(color: ArthaColors.textSecondary),
                        ),
                      ),
                    )
                  else
                    ..._connections.map((conn) {
                      final id = (conn['id'] ?? '').toString();
                      final title = (conn['display_name'] ??
                              conn['provider_id'] ??
                              'Source')
                          .toString();
                      final status = (conn['status'] ?? 'unknown').toString();
                      final freshness =
                          (conn['freshness_status'] ?? 'unknown').toString();
                      final isDisconnected =
                          status.toLowerCase() == 'disconnected';
                      return Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        child: ListTile(
                          title: Row(
                            children: [
                              Expanded(
                                child: Text(
                                  title,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                              _statusChip(status),
                            ],
                          ),
                          subtitle: Padding(
                            padding: const EdgeInsets.only(top: 4),
                            child: Text(
                              'Provider: ${conn['provider_id']} · Freshness: $freshness',
                              style: const TextStyle(fontSize: 12),
                            ),
                          ),
                          trailing: !isDisconnected
                              ? TextButton(
                                  onPressed: _busy
                                      ? null
                                      : () => _disconnectConnection(id),
                                  child: const Text(
                                    'Disconnect',
                                    style: TextStyle(color: ArthaColors.danger),
                                  ),
                                )
                              : null,
                        ),
                      );
                    }),
                  if (_providers.isNotEmpty) ...[
                    const SizedBox(height: 16),
                    Text(
                      'Supported Providers',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 8),
                    ..._providers.map((p) => Card(
                          margin: const EdgeInsets.only(bottom: 8),
                          child: ListTile(
                            leading: const Icon(Icons.account_balance_outlined,
                                color: ArthaColors.primary),
                            title: Text(
                              (p['display_name'] ?? p['provider_id'] ?? '')
                                  .toString(),
                              style: const TextStyle(fontWeight: FontWeight.w700),
                            ),
                            subtitle: Text(
                              (p['limitations'] ?? '').toString(),
                              style: const TextStyle(fontSize: 12),
                            ),
                          ),
                        )),
                  ],
                ],
              ),
            ),
    );
  }
}
