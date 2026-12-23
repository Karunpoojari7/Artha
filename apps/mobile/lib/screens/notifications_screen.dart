import 'package:material_ui/material_ui.dart';
import '../core/auth_controller.dart';
import '../core/format.dart';
import '../widgets/artha_widgets.dart';

class NotificationsScreen extends StatefulWidget {
  final AuthController auth;
  const NotificationsScreen({super.key, required this.auth});

  @override
  State<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends State<NotificationsScreen> {
  bool _loading = true;
  String? _error;
  List<dynamic> _items = const [];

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
      final res = await widget.auth.api.request('/notifications', token: token);
      final list = res is Map<String, dynamic>
          ? (res['items'] as List<dynamic>? ?? const [])
          : (res as List<dynamic>? ?? const []);
      if (!mounted) return;
      setState(() {
        _items = list;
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

  Future<void> _markRead(String id) async {
    final token = widget.auth.accessToken;
    if (token == null) return;
    await widget.auth.api.request('/notifications/$id/read', method: 'POST', token: token);
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('In-App Notifications')),
      body: _loading
          ? const LoadingPanel()
          : _error != null
              ? Padding(padding: const EdgeInsets.all(16), child: ErrorPanel(message: _error!, onRetry: _load))
              : _items.isEmpty
                  ? const EmptyPanel(
                      title: 'No notifications',
                      subtitle: 'In-app notifications appear here (push delivery is not enabled).',
                    )
                  : ListView.builder(
                      padding: const EdgeInsets.all(16),
                      itemCount: _items.length,
                      itemBuilder: (_, i) {
                        final n = _items[i] as Map<String, dynamic>;
                        final isRead = n['is_read'] == true;
                        return Card(
                          margin: const EdgeInsets.only(bottom: 8),
                          child: ListTile(
                            title: Text(n['title'].toString(), style: TextStyle(fontSize: 13, fontWeight: isRead ? FontWeight.w400 : FontWeight.w700)),
                            subtitle: Text('${n['body'] ?? ''}\n${formatTimestamp(n['created_at']?.toString())}', style: const TextStyle(fontSize: 11)),
                            trailing: isRead
                                ? const Icon(Icons.done_all, size: 16, color: Color(0xFF64748B))
                                : TextButton(
                                    onPressed: () => _markRead(n['id'].toString()),
                                    child: const Text('Mark read'),
                                  ),
                          ),
                        );
                      },
                    ),
    );
  }
}
