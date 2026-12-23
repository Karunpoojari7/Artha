import 'package:material_ui/material_ui.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';

class AlertsScreen extends StatefulWidget {
  final AuthController auth;
  const AlertsScreen({super.key, required this.auth});

  @override
  State<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends State<AlertsScreen> {
  bool _loading = true;
  String? _error;
  String _severity = '';
  String _status = '';
  List<dynamic> _alerts = const [];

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
      final params = <String>[];
      if (_severity.isNotEmpty) params.add('severity=$_severity');
      if (_status.isNotEmpty) params.add('status=$_status');
      final qs = params.isEmpty ? '' : '?${params.join('&')}';
      final res = await widget.auth.api.request('/alerts$qs', token: token);
      final list = res is Map<String, dynamic>
          ? (res['items'] as List<dynamic>? ?? const [])
          : (res as List<dynamic>? ?? const []);
      if (!mounted) return;
      setState(() {
        _alerts = list;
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

  Future<void> _openDetail(String alertId) async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    try {
      final detail = await widget.auth.api.request('/alerts/$alertId', token: token) as Map<String, dynamic>;
      if (!mounted) return;
      await showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        builder: (ctx) => Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      detail['title'].toString(),
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                    ),
                  ),
                  StatusBadge(value: detail['severity'].toString()),
                ],
              ),
              const SizedBox(height: 8),
              if (detail['summary'] != null) Text(detail['summary'].toString(), style: const TextStyle(fontSize: 13)),
              const SizedBox(height: 12),
              Wrap(
                spacing: 8,
                children: [
                  OutlinedButton(
                    onPressed: () async {
                      final ok = await confirmActionDialog(
                        ctx,
                        title: 'Acknowledge Alert',
                        body: 'Transition this alert to ACKNOWLEDGED?',
                      );
                      if (!ok) return;
                      await widget.auth.api.request('/alerts/$alertId/acknowledge', method: 'POST', token: token);
                      if (ctx.mounted) Navigator.pop(ctx);
                      await _load();
                    },
                    child: const Text('Acknowledge'),
                  ),
                  if (widget.auth.isAnalystOrAdmin)
                    FilledButton(
                      onPressed: () async {
                        final ok = await confirmActionDialog(
                          ctx,
                          title: 'Escalate Alert',
                          body: 'Escalate this alert to senior review?',
                          confirmLabel: 'Escalate',
                        );
                        if (!ok) return;
                        await widget.auth.api.request(
                          '/alerts/$alertId/escalate',
                          method: 'POST',
                          token: token,
                          body: {'reason': 'Escalated via ARTHA Mobile Console'},
                        );
                        if (ctx.mounted) Navigator.pop(ctx);
                        await _load();
                      },
                      child: const Text('Escalate'),
                    ),
                ],
              ),
            ],
          ),
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          child: Row(
            children: [
              Expanded(
                child: DropdownButtonFormField<String>(
                  initialValue: _severity,
                  decoration: const InputDecoration(labelText: 'Severity'),
                  items: const [
                    DropdownMenuItem(value: '', child: Text('All')),
                    DropdownMenuItem(value: 'CRITICAL', child: Text('CRITICAL')),
                    DropdownMenuItem(value: 'HIGH', child: Text('HIGH')),
                    DropdownMenuItem(value: 'MEDIUM', child: Text('MEDIUM')),
                    DropdownMenuItem(value: 'LOW', child: Text('LOW')),
                  ],
                  onChanged: (v) {
                    _severity = v ?? '';
                    _load();
                  },
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: DropdownButtonFormField<String>(
                  initialValue: _status,
                  decoration: const InputDecoration(labelText: 'Status'),
                  items: const [
                    DropdownMenuItem(value: '', child: Text('All')),
                    DropdownMenuItem(value: 'NEW', child: Text('NEW')),
                    DropdownMenuItem(value: 'ACKNOWLEDGED', child: Text('ACKNOWLEDGED')),
                    DropdownMenuItem(value: 'IN_REVIEW', child: Text('IN_REVIEW')),
                    DropdownMenuItem(value: 'ESCALATED', child: Text('ESCALATED')),
                    DropdownMenuItem(value: 'RESOLVED', child: Text('RESOLVED')),
                  ],
                  onChanged: (v) {
                    _status = v ?? '';
                    _load();
                  },
                ),
              ),
            ],
          ),
        ),
        Expanded(
          child: _loading
              ? const LoadingPanel(message: 'Loading alerts...')
              : _error != null
                  ? Padding(padding: const EdgeInsets.all(16), child: ErrorPanel(message: _error!, onRetry: _load))
                  : _alerts.isEmpty
                      ? const EmptyPanel(title: 'No alerts found')
                      : RefreshIndicator(
                          onRefresh: _load,
                          child: ListView.builder(
                            padding: const EdgeInsets.all(16),
                            itemCount: _alerts.length,
                            itemBuilder: (_, i) {
                              final a = _alerts[i] as Map<String, dynamic>;
                              final exp = a['financial_exposure_minor'] as int?;
                              return Card(
                                margin: const EdgeInsets.only(bottom: 10),
                                child: ListTile(
                                  onTap: () => _openDetail(a['id'].toString()),
                                  title: Text(a['title'].toString(), style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                                  subtitle: Text(
                                    '${formatTimestamp(a['created_at']?.toString())}${exp != null ? ' · ${formatPaiseToInr(exp)}' : ''}',
                                    style: const TextStyle(fontSize: 11),
                                  ),
                                  trailing: Column(
                                    mainAxisAlignment: MainAxisAlignment.center,
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      StatusBadge(value: a['severity'].toString()),
                                      const SizedBox(height: 4),
                                      StatusBadge(value: a['status'].toString()),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
        ),
      ],
    );
  }
}
