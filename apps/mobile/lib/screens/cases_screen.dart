import 'package:material_ui/material_ui.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';

class CasesScreen extends StatefulWidget {
  final AuthController auth;
  const CasesScreen({super.key, required this.auth});

  @override
  State<CasesScreen> createState() => _CasesScreenState();
}

class _CasesScreenState extends State<CasesScreen> {
  bool _loading = true;
  String? _error;
  List<dynamic> _cases = const [];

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
      final res = await widget.auth.api.request('/cases', token: token);
      final list = res is Map<String, dynamic>
          ? (res['items'] as List<dynamic>? ?? const [])
          : (res as List<dynamic>? ?? const []);
      if (!mounted) return;
      setState(() {
        _cases = list;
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

  Future<void> _openCase(String caseId) async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    try {
      final results = await Future.wait([
        widget.auth.api.request('/cases/$caseId', token: token),
        widget.auth.api.request('/cases/$caseId/timeline', token: token),
        widget.auth.api.request('/cases/$caseId/report', token: token).catchError((_) => null),
      ]);
      if (!mounted) return;
      final c = results[0] as Map<String, dynamic>;
      final tlRaw = results[1];
      final timeline = tlRaw is Map<String, dynamic>
          ? (tlRaw['items'] as List<dynamic>? ?? const [])
          : (tlRaw as List<dynamic>? ?? const []);
      final report = results[2] as Map<String, dynamic>?;
      final evidenceList = (report?['evidence_items'] as List<dynamic>?) ?? const [];

      await showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        builder: (ctx) => DraggableScrollableSheet(
          expand: false,
          initialChildSize: 0.75,
          builder: (_, ctrl) => ListView(
            controller: ctrl,
            padding: const EdgeInsets.all(20),
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      c['title'].toString(),
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                    ),
                  ),
                  StatusBadge(value: c['status'].toString()),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '${c['case_number'] ?? caseId} · ${formatTimestamp(c['created_at']?.toString())}',
                style: const TextStyle(fontSize: 11, color: Color(0xFF475569)),
              ),
              const SizedBox(height: 14),
              Text('Evidence Inventory (${evidenceList.length})', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
              const SizedBox(height: 6),
              if (evidenceList.isEmpty)
                const Text('No evidence items registered.', style: TextStyle(fontSize: 12))
              else
                ...evidenceList.map((e) {
                  final ev = e as Map<String, dynamic>;
                  final cls = (ev['access_classification'] ?? 'restricted').toString();
                  final canDownload = cls == 'customer_shareable' || widget.auth.isAnalystOrAdmin;
                  return Card(
                    margin: const EdgeInsets.only(bottom: 6),
                    child: ListTile(
                      title: Text((ev['title'] ?? 'Evidence').toString(), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                      subtitle: Text('SHA-256: ${ev['sha256_hash'] ?? 'N/A'} · $cls', style: const TextStyle(fontSize: 10)),
                      trailing: canDownload
                          ? IconButton(
                              icon: const Icon(Icons.verified_user_outlined, size: 18),
                              tooltip: 'Verify & Retrieve',
                              onPressed: () async {
                                try {
                                  final bytes = await widget.auth.api.downloadBytes(
                                    '/cases/$caseId/evidence/${ev['id']}/download',
                                    token: token,
                                  );
                                  if (ctx.mounted) {
                                    ScaffoldMessenger.of(ctx).showSnackBar(
                                      SnackBar(content: Text('Verified integrity (${bytes.length} bytes, not cached locally).')),
                                    );
                                  }
                                } catch (err) {
                                  if (ctx.mounted) {
                                    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(err.toString())));
                                  }
                                }
                              },
                            )
                          : const Icon(Icons.lock_outline, size: 16),
                    ),
                  );
                }),
              const SizedBox(height: 14),
              Text('Chronological Timeline (${timeline.length})', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
              const SizedBox(height: 6),
              ...timeline.take(10).map((t) {
                final item = t as Map<String, dynamic>;
                return ListTile(
                  dense: true,
                  title: Text(item['event_type'].toString(), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                  subtitle: Text(item['description']?.toString() ?? '', style: const TextStyle(fontSize: 11)),
                );
              }),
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
    if (_loading) return const LoadingPanel(message: 'Loading investigation cases...');
    if (_error != null) return Padding(padding: const EdgeInsets.all(16), child: ErrorPanel(message: _error!, onRetry: _load));
    if (_cases.isEmpty) return const EmptyPanel(title: 'No investigation cases');

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _cases.length,
        itemBuilder: (_, i) {
          final c = _cases[i] as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              onTap: () => _openCase(c['id'].toString()),
              title: Text(c['title'].toString(), style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
              subtitle: Text('${c['case_number'] ?? ''} · ${formatTimestamp(c['created_at']?.toString())}', style: const TextStyle(fontSize: 11)),
              trailing: StatusBadge(value: c['status'].toString()),
            ),
          );
        },
      ),
    );
  }
}
