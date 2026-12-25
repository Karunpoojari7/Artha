import 'package:material_ui/material_ui.dart';

class ArthaColors {
  // ARTHA Design System v2.0 — Light Intelligence Blue (60 / 30 / 10)
  // 60% Primary: Ice Blue (#EAF3FF) & Supporting (#F4F8FF)
  // 30% Secondary: Clean White (#FFFFFF) & Supporting Slate (#DCE9F8)
  // 10% Accent: Electric Royal Blue (#0757D5) & Interactive (#1265E8)
  static const background = Color(0xFFEAF3FF);
  static const backgroundSupporting = Color(0xFFF4F8FF);
  static const surface = Color(0xFFFFFFFF);
  static const surfaceSlate = Color(0xFFDCE9F8);

  static const primary = Color(0xFF0757D5);
  static const secondary = Color(0xFF1265E8);
  static const accent = Color(0xFF3985D9);

  // Supporting semantic & neutral tokens
  static const navy = Color(0xFF102B50);
  static const slateBlue = Color(0xFF4773A8);
  static const textPrimary = Color(0xFF102B50);
  static const textSecondary = Color(0xFF64748B);
  static const border = Color(0xFFD5E3F4);

  static const blue = secondary;
  static const canvas = background;
  static const info = Color(0xFF3985D9);
  static const danger = Color(0xFFDC4C55);
  static const warning = Color(0xFFE6A23C);
  static const success = Color(0xFF16A085);
}

ThemeData buildArthaTheme() {
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: ArthaColors.background,
    colorScheme: const ColorScheme.light(
      primary: ArthaColors.primary,
      secondary: ArthaColors.secondary,
      tertiary: ArthaColors.accent,
      surface: ArthaColors.surface,
      error: ArthaColors.danger,
      onPrimary: Colors.white,
      onSecondary: Colors.white,
      onSurface: ArthaColors.textPrimary,
    ),
    textTheme: const TextTheme(
      displaySmall: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.5,
      ),
      headlineSmall: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w700,
      ),
      titleMedium: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w600,
      ),
      bodyMedium: TextStyle(
        color: ArthaColors.textPrimary,
      ),
      bodySmall: TextStyle(
        color: ArthaColors.textSecondary,
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: ArthaColors.surface,
      foregroundColor: ArthaColors.navy,
      elevation: 0,
      centerTitle: false,
      surfaceTintColor: Colors.transparent,
    ),
    cardTheme: CardThemeData(
      color: ArthaColors.surface,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: ArthaColors.border),
      ),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: ArthaColors.primary,
        foregroundColor: Colors.white,
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: ArthaColors.navy,
        backgroundColor: ArthaColors.surface,
        side: const BorderSide(color: ArthaColors.border),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: ArthaColors.backgroundSupporting,
      labelStyle: const TextStyle(color: ArthaColors.textSecondary),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: ArthaColors.primary, width: 1.8),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    ),
  );
}
