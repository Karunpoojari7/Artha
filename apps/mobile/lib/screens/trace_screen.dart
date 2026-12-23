import 'package:material_ui/material_ui.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';

class TraceScreen extends StatefulWidget {
  final AuthController auth;
  const TraceScreen({super.key, required this.auth});

  @override
  State<TraceScreen> createState() => _TraceScreenState();
}

class _TraceScreenState extends State<TraceScreen> {
  bool _loading = true;
  String? _error;
  List<dynamic> _nodes = const [];
  List<dynamic> _edges = const [];
  List<dynamic> _paths = const [];
  String? _traceDirection;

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
      final res = await Future.wait([
        widget.auth.api.request('/trace/graph/nodes?limit=25', token: token),
        widget.auth.api.request('/trace/graph/edges?limit=40', token: token),
      ]);
      if (!mounted) return;
      final nRaw = res[0];
      final eRaw = res[1];
      setState(() {
        _nodes = nRaw is Map<String, dynamic> ? (nRaw['items'] as List<dynamic>? ?? const []) : (nRaw as List<dynamic>? ?? const []);
        _edges = eRaw is Map<String, dynamic> ? (eRaw['items'] as List<dynamic>? ?? const []) : (eRaw as List<dynamic>? ?? const []);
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

  Future<void> _traceNode(String entityId, String direction) async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    try {
      final res = await widget.auth.api.request(
        '/trace/$direction',
        method: 'POST',
        token: token,
        body: {'entity_id': entityId, 'max_hops': 3},
      ) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _traceDirection = direction;
        _paths = (res['paths'] as List<dynamic>?) ?? const [];
      });
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const LoadingPanel(message: 'Loading TRACE graph...');
    if (_error != null) return Padding(padding: const EdgeInsets.all(16), child: ErrorPanel(message: _error!, onRetry: _load));

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Investigative Lead View: Observed and inferred entity links do not establish criminal intent.',
            style: TextStyle(fontSize: 11, color: Color(0xFF475569)),
          ),
          const SizedBox(height: 12),
          Text('Entities (${_nodes.length})', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
          const SizedBox(height: 8),
          if (_nodes.isEmpty)
            const EmptyPanel(title: 'No TRACE entities yet')
          else
            ..._nodes.map((n) {
              final node = n as Map<String, dynamic>;
              final label = (node['display_label'] ?? node['normalized_key'] ?? node['id']).toString();
              final resStatus = (node['resolution_status'] ?? 'CONFIRMED').toString();
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(child: Text(label, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13))),
                          StatusBadge(value: resStatus),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text('Type: ${node['entity_type']}', style: const TextStyle(fontSize: 11, color: Color(0xFF475569))),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          OutlinedButton(
                            onPressed: () => _traceNode(node['id'].toString(), 'forward'),
                            child: const Text('Trace Forward', style: TextStyle(fontSize: 12)),
                          ),
                          const SizedBox(width: 8),
                          OutlinedButton(
                            onPressed: () => _traceNode(node['id'].toString(), 'backward'),
                            child: const Text('Trace Backward', style: TextStyle(fontSize: 12)),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              );
            }),
          const SizedBox(height: 12),
          Text('Relationships (${_edges.length})', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
          const SizedBox(height: 8),
          ..._edges.take(15).map((e) {
            final edge = e as Map<String, dynamic>;
            final inferred = edge['is_inferred'] == true;
            final amt = (edge['total_amount_minor'] as num?)?.toInt();
            return Card(
              margin: const EdgeInsets.only(bottom: 6),
              child: ListTile(
                dense: true,
                title: Text('${edge['relationship_type']} (${inferred ? 'INFERRED' : 'CONFIRMED'})', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                subtitle: Text(amt != null ? formatPaiseToInr(amt) : 'Evidence link', style: const TextStyle(fontSize: 11)),
              ),
            );
          }),
          if (_traceDirection != null) ...[
            const SizedBox(height: 12),
            Text('Bounded $_traceDirection paths (${_paths.length})', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
            const SizedBox(height: 6),
            ..._paths.map((p) {
              final path = p as Map<String, dynamic>;
              return Card(
                child: ListTile(
                  title: Text('${path['hops']} hop(s)', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                  subtitle: Text((path['summary'] ?? '').toString(), style: const TextStyle(fontSize: 11)),
                ),
              );
            }),
          ],
        ],
      ),
    );
  }
}
