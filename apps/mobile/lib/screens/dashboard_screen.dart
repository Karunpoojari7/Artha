import 'package:material_ui/material_ui.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';

class DashboardScreen extends StatefulWidget {
  final AuthController auth;
  const DashboardScreen({super.key, required this.auth});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _metrics;
  List<dynamic> _cases = const [];
  Map<String, dynamic>? _intelOverview;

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
        widget.auth.api.request('/alerts/dashboard/metrics', token: token),
        widget.auth.api.request('/cases', token: token),
        widget.auth.api.request('/intel/overview', token: token).catchError((_) => null),
      ]);
      if (!mounted) return;
      final casesPayload = results[1];
      final casesList = casesPayload is Map<String, dynamic>
          ? (casesPayload['items'] as List<dynamic>? ?? const [])
          : (casesPayload as List<dynamic>? ?? const []);
      setState(() {
        _metrics = results[0] as Map<String, dynamic>?;
        _cases = casesList;
        _intelOverview = results[2] as Map<String, dynamic>?;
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
    if (_loading) return const LoadingPanel(message: 'Loading executive overview...');
    if (_error != null) return Padding(padding: const EdgeInsets.all(16), child: ErrorPanel(message: _error!, onRetry: _load));

    final bySev = (_metrics?['by_severity'] as Map<String, dynamic>?) ?? const {};
    final critHigh = ((bySev['CRITICAL'] as num?)?.toInt() ?? 0) + ((bySev['HIGH'] as num?)?.toInt() ?? 0);
    final openCases = _cases.where((c) {
      final st = (c['status'] ?? '').toString().toUpperCase();
      return st != 'RESOLVED' && st != 'CLOSED';
    }).length;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              SizedBox(
                width: 170,
                child: MetricCard(
                  title: 'Total Alerts',
                  value: '${_metrics?['total_alerts'] ?? '—'}',
                  subtitle: 'Authorized scope',
                ),
              ),
              SizedBox(
                width: 170,
                child: MetricCard(
                  title: 'Open Alerts',
                  value: '${_metrics?['open_alerts'] ?? '—'}',
                  subtitle: 'Needs triage',
                ),
              ),
              SizedBox(
                width: 170,
                child: MetricCard(
                  title: 'Critical / High',
                  value: '$critHigh',
                  subtitle: 'Priority queue',
                ),
              ),
              SizedBox(
                width: 170,
                child: MetricCard(
                  title: 'Open Cases',
                  value: '$openCases',
                  subtitle: '${_cases.length} total cases',
                ),
              ),
            ],
          ),
          if (_intelOverview != null) ...[
            const SizedBox(height: 16),
            Card(
              child: ListTile(
                leading: const Icon(Icons.radar, color: Color(0xFF1D4ED8)),
                title: const Text('ARTHA INTEL Summary', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
                subtitle: Text(
                  '${_intelOverview!['total_findings'] ?? 0} lead(s) · ${_intelOverview!['unreviewed_findings'] ?? 0} unreviewed',
                  style: const TextStyle(fontSize: 12),
                ),
              ),
            ),
          ],
          const SizedBox(height: 16),
          const Text('Recent Investigation Cases', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
          const SizedBox(height: 8),
          if (_cases.isEmpty)
            const EmptyPanel(title: 'No cases yet', subtitle: 'Cases created from alerts appear here.')
          else
            ..._cases.take(5).map((c) {
              final item = c as Map<String, dynamic>;
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  title: Text(item['title'].toString(), style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                  subtitle: Text(formatTimestamp(item['created_at']?.toString()), style: const TextStyle(fontSize: 11)),
                  trailing: StatusBadge(value: (item['status'] ?? '').toString()),
                ),
              );
            }),
        ],
      ),
    );
  }
}
