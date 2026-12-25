import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../widgets/artha_logo.dart';
import '../widgets/artha_widgets.dart';
import 'scam_detector_screen.dart';
import 'security_settings_screen.dart';

class CustomerDashboardScreen extends StatefulWidget {
  final AuthController auth;
  const CustomerDashboardScreen({super.key, required this.auth});

  @override
  State<CustomerDashboardScreen> createState() =>
      _CustomerDashboardScreenState();
}

class _CustomerDashboardScreenState extends State<CustomerDashboardScreen> {
  bool _loading = true;
  String? _error;
  List<dynamic> _connections = const [];
  List<dynamic> _transactions = const [];
  List<dynamic> _alerts = const [];
  Map<String, dynamic>? _metrics;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.auth.api.request('/connections', token: token).catchError((_) => const []),
        widget.auth.api.request('/transactions?limit=10', token: token).catchError((_) => const []),
        widget.auth.api.request('/alerts', token: token).catchError((_) => const []),
        widget.auth.api.request('/alerts/dashboard/metrics', token: token).catchError((_) => null),
      ]);
      if (!mounted) return;
      List<dynamic> extractList(dynamic payload) {
        if (payload is List<dynamic>) return payload;
        if (payload is Map<String, dynamic> && payload['items'] is List<dynamic>) {
          return payload['items'] as List<dynamic>;
        }
        return const [];
      }

      setState(() {
        _connections = extractList(results[0]);
        _transactions = extractList(results[1]);
        _alerts = extractList(results[2]);
        _metrics = results[3] as Map<String, dynamic>?;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.auth.user;
    final greetingName =
        user?.displayName ?? user?.email ?? user?.phone ?? 'ARTHA Member';
    final openAlerts = (_metrics?['open_alerts'] as num?)?.toInt() ?? _alerts.length;

    return Scaffold(
      backgroundColor: ArthaColors.background,
      appBar: AppBar(
        title: const Row(
          children: [
            ArthaLogo(size: 28, darkBackground: true, showWordmark: false),
            SizedBox(width: 10),
            Text(
              'ARTHA Protection',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.radar_outlined),
            tooltip: 'Scam Detector',
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => ScamDetectorScreen(auth: widget.auth),
                ),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.security_outlined),
            tooltip: 'Security & MFA',
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SecuritySettingsScreen(auth: widget.auth),
                ),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh',
            onPressed: _load,
          ),
          IconButton(
            icon: const Icon(Icons.logout),
            tooltip: 'Sign out',
            onPressed: () async {
              final ok = await confirmActionDialog(
                context,
                title: 'Sign out',
                body: 'Revoke refresh session and clear encrypted tokens?',
                confirmLabel: 'Sign out',
              );
              if (ok) await widget.auth.logout();
            },
          ),
        ],
      ),
      body: _loading
          ? const LoadingPanel(message: 'Loading your security overview...')
          : _error != null
              ? Padding(
                  padding: const EdgeInsets.all(16),
                  child: ErrorPanel(message: _error!, onRetry: _load),
                )
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
                      Container(
                        padding: const EdgeInsets.all(20),
                        decoration: BoxDecoration(
                          gradient: const LinearGradient(
                            colors: [ArthaColors.primary, ArthaColors.secondary],
                            begin: Alignment.topLeft,
                            end: Alignment.bottomRight,
                          ),
                          borderRadius: BorderRadius.circular(16),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Welcome, $greetingName',
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 18,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              openAlerts == 0
                                  ? 'ARTHA GUARD & SENTINEL active · No open alerts'
                                  : '$openAlerts open security alert(s) require review',
                              style: const TextStyle(
                                color: ArthaColors.accent,
                                fontSize: 13,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 16),
                      Wrap(
                        spacing: 12,
                        runSpacing: 12,
                        children: [
                          SizedBox(
                            width: 170,
                            child: MetricCard(
                              title: 'Connections',
                              value: '${_connections.length}',
                              subtitle: 'Authorized accounts',
                            ),
                          ),
                          SizedBox(
                            width: 170,
                            child: MetricCard(
                              title: 'Open Alerts',
                              value: '$openAlerts',
                              subtitle: 'SENTINEL & TRACE',
                            ),
                          ),
                          SizedBox(
                            width: 170,
                            child: MetricCard(
                              title: 'Transactions',
                              value: '${_transactions.length}',
                              subtitle: 'Recent monitored',
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 20),
                      const Text(
                        'Recent Monitored Transactions',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                          color: ArthaColors.textPrimary,
                        ),
                      ),
                      const SizedBox(height: 8),
                      if (_transactions.isEmpty)
                        const Card(
                          child: Padding(
                            padding: EdgeInsets.all(16),
                            child: Text(
                              'No transactions ingested yet. Connect an authorized account or import a statement to begin monitoring.',
                              style: TextStyle(
                                fontSize: 13,
                                color: ArthaColors.textSecondary,
                              ),
                            ),
                          ),
                        )
                      else
                        ..._transactions.take(5).map((tx) {
                          final m = tx as Map<String, dynamic>;
                          final amountPaise =
                              (m['amount_paise'] as num?)?.toInt() ?? 0;
                          final dir = (m['direction'] ?? 'DEBIT').toString();
                          final cp =
                              (m['counterparty'] ?? m['merchant_name'] ?? 'Transfer')
                                  .toString();
                          return Card(
                            margin: const EdgeInsets.only(bottom: 8),
                            child: ListTile(
                              leading: CircleAvatar(
                                backgroundColor: ArthaColors.background,
                                child: Icon(
                                  dir.toUpperCase() == 'CREDIT'
                                      ? Icons.arrow_downward
                                      : Icons.arrow_upward,
                                  color: ArthaColors.primary,
                                  size: 18,
                                ),
                              ),
                              title: Text(
                                cp,
                                style: const TextStyle(
                                  fontWeight: FontWeight.w600,
                                  fontSize: 14,
                                ),
                              ),
                              subtitle: Text(
                                '${m['channel'] ?? m['tx_type'] ?? 'UPI'} · $dir',
                                style: const TextStyle(
                                  fontSize: 12,
                                  color: ArthaColors.textSecondary,
                                ),
                              ),
                              trailing: Text(
                                formatPaiseToInr(amountPaise),
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                  color: ArthaColors.textPrimary,
                                ),
                              ),
                            ),
                          );
                        }),
                    ],
                  ),
                ),
    );
  }
}
