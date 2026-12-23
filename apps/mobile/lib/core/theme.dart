import 'package:material_ui/material_ui.dart';

class ArthaColors {
  static const navy = Color(0xFF0F172A);
  static const blue = Color(0xFF1D4ED8);
  static const canvas = Color(0xFFF8FAFC);
  static const surface = Color(0xFFFFFFFF);
  static const border = Color(0xFFE2E8F0);
  static const textPrimary = Color(0xFF0F172A);
  static const textSecondary = Color(0xFF475569);
  static const danger = Color(0xFFB91C1C);
  static const warning = Color(0xFFB45309);
  static const success = Color(0xFF047857);
}

ThemeData buildArthaTheme() {
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: ArthaColors.canvas,
    colorScheme: const ColorScheme.light(
      primary: ArthaColors.blue,
      secondary: ArthaColors.navy,
      surface: ArthaColors.surface,
      error: ArthaColors.danger,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: ArthaColors.navy,
      foregroundColor: Colors.white,
      elevation: 0,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: ArthaColors.surface,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: const BorderSide(color: ArthaColors.border),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: ArthaColors.surface,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(8),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(8),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
    ),
  );
}
