import 'package:material_ui/material_ui.dart';

import '../screens/anomaly_tab_view.dart';
import '../screens/connections_consents_screen.dart';
import '../screens/notifications_screen.dart';
import '../screens/scam_detector_screen.dart';
import '../screens/security_settings_screen.dart';
import '../screens/transactions_intel_screen.dart';
import 'auth_controller.dart';

/// Single source of truth for all customer-shell navigation destinations.
enum ArthaCustomerDestination {
  home,
  transactions,
  intelligence,
  investigation,
  behaviourProfile,
  alerts,
  reports,
  scamScanner,
  connectionsConsents,
  securitySettings,
  education,
  analystConsole,
  account,
}

void openCustomerDestination(
  BuildContext context, {
  required ArthaCustomerDestination destination,
  required AuthController auth,
  required List<dynamic> transactions,
  required void Function(int tabIndex) selectTab,
  required WidgetBuilder educationBuilder,
}) {
  void pushPage(String title, Widget body) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => Scaffold(
          appBar: AppBar(title: Text(title)),
          body: body,
        ),
      ),
    );
  }

  switch (destination) {
    case ArthaCustomerDestination.home:
      selectTab(0);
      return;
    case ArthaCustomerDestination.transactions:
      selectTab(1);
      return;
    case ArthaCustomerDestination.intelligence:
      selectTab(2);
      return;
    case ArthaCustomerDestination.account:
      selectTab(3);
      return;
    case ArthaCustomerDestination.investigation:
      pushPage(
        'Transaction Intelligence',
        AnomalyTabView(auth: auth, transactions: transactions, initialViewIndex: 1),
      );
      return;
    case ArthaCustomerDestination.behaviourProfile:
      pushPage(
        'Behavioural Profile',
        AnomalyTabView(auth: auth, transactions: transactions, initialViewIndex: 2),
      );
      return;
    case ArthaCustomerDestination.alerts:
      Navigator.of(context).push(
        MaterialPageRoute<void>(builder: (_) => NotificationsScreen(auth: auth)),
      );
      return;
    case ArthaCustomerDestination.reports:
      pushPage(
        'Reports & Exports',
        AnomalyTabView(auth: auth, transactions: transactions, initialViewIndex: 6),
      );
      return;
    case ArthaCustomerDestination.scamScanner:
      Navigator.of(context).push(
        MaterialPageRoute<void>(builder: (_) => ScamDetectorScreen(auth: auth)),
      );
      return;
    case ArthaCustomerDestination.connectionsConsents:
      Navigator.of(context).push(
        MaterialPageRoute<void>(builder: (_) => ConnectionsConsentsScreen(auth: auth)),
      );
      return;
    case ArthaCustomerDestination.securitySettings:
      Navigator.of(context).push(
        MaterialPageRoute<void>(builder: (_) => SecuritySettingsScreen(auth: auth)),
      );
      return;
    case ArthaCustomerDestination.education:
      Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (ctx) => Scaffold(
            appBar: AppBar(title: const Text('Safety & Scam Education')),
            body: educationBuilder(ctx),
          ),
        ),
      );
      return;
    case ArthaCustomerDestination.analystConsole:
      if (!auth.isAnalystOrAdmin) return;
      pushPage('Analyst Tx & INTEL', TransactionsIntelScreen(auth: auth));
      return;
  }
}
