import 'dart:convert';

import 'package:contracts/contracts.dart';
import 'package:html/parser.dart' as html;

import 'content_source_failure.dart';
import 'cross_match.dart';
import 'film2media_account.dart';

/// IMDb-aware title search and stream extraction for an authenticated account.
/// Search is capped by the provider's observed ten-result suggestion response;
/// no paging contract is inferred from that endpoint.
class Film2MediaProvider implements SourceProvider {
  Film2MediaProvider({required this.account});

  final Film2MediaAccount account;
  final Map<String, _Film2MediaTitle> _recentSearch = {};

  @override
  String get id => 'film2media';

  @override
  String get displayName => 'Film2Media';

  @override
  Future<MediaPage> browse(BrowseQuery query) async =>
      MediaPage(items: const [], total: null, hasMore: false);

  @override
  Future<MediaPage> search(String query, {int limit = 50}) async {
    final trimmed = query.trim();
    if (trimmed.isEmpty || limit <= 0) {
      return MediaPage(items: const [], total: 0, hasMore: false);
    }
    final results = await _searchTitles(trimmed);
    _recentSearch
      ..clear()
      ..addEntries(results.map((result) => MapEntry(result.item.id, result)));
    final items = results.take(limit).map((result) => result.item).toList();
    return MediaPage(items: items, total: null, hasMore: false);
  }

  Future<List<_Film2MediaTitle>> _searchTitles(String query) async {
    final response = await account.postAuthenticatedForm(
      account.origin.resolve('/quick-search'),
      {'q': query, 'sort': 'modified_at:desc'},
    );
    if (response.statusCode != 200 ||
        response.contentType != 'application/json') {
      throw const ContentSourceFailure.invalidResponse();
    }
    return _parseResults(
      utf8.decode(response.body, allowMalformed: true),
      account.siteOrigin,
    );
  }

  @override
  Future<List<SourceSpec>> resolve(MediaItem item) async {
    final series = item.kind == MediaKind.episode;
    if (series && (item.seasonNumber == null || item.episodeNumber == null)) {
      throw const ContentSourceFailure.notFound(
        'Choose a season and episode first.',
      );
    }
    if (!series && item.kind != MediaKind.movie) {
      throw const ContentSourceFailure.notFound(
        'The Film2Media title kind does not match.',
      );
    }
    final candidate = await _findTitle(item);
    final baseId = candidate.item.id;
    final expectedImdb = item.imdbId ?? candidate.item.imdbId;
    if (expectedImdb == null) {
      throw const ContentSourceFailure.notFound('This title has no IMDb id.');
    }
    if (candidate.item.kind != item.kind ||
        (candidate.item.imdbId != null &&
            candidate.item.imdbId != expectedImdb) ||
        (candidate.item.year != null &&
            item.year != null &&
            candidate.item.year != item.year)) {
      throw const ContentSourceFailure.notFound(
        'The provider result does not match the selected IMDb title and year.',
      );
    }
    final response = await account.getAuthenticated(candidate.page);
    if (response.statusCode != 200 || response.contentType != 'text/html') {
      throw const ContentSourceFailure.invalidResponse();
    }
    final document = html.parse(
      utf8.decode(response.body, allowMalformed: true),
    );
    final pageImdb = _pageImdb(document);
    final canonicalPath = document
        .querySelector('meta[property="og:url"]')
        ?.attributes['content'];
    final canonicalPage = canonicalPath == null
        ? null
        : account.siteOrigin.resolve(canonicalPath);
    final matchesCataloguePage =
        pageImdb == null &&
        candidate.item.imdbId == expectedImdb &&
        canonicalPage != null &&
        Film2MediaAccount.isKnownProviderOrigin(canonicalPage) &&
        canonicalPage.path == candidate.page.path;
    if (pageImdb != expectedImdb && !matchesCataloguePage) {
      throw const ContentSourceFailure.notFound(
        'The provider page IMDb id did not match.',
      );
    }
    final specs = _parseDownloads(
      document,
      origin: account.siteOrigin,
      id: baseId,
      series: series,
      season: item.seasonNumber,
      episode: item.episodeNumber,
    );
    if (specs.isEmpty) {
      throw const ContentSourceFailure.notFound(
        'No matching downloads were found.',
      );
    }
    return specs;
  }

  Future<_Film2MediaTitle> _findTitle(MediaItem item) async {
    final parsedId = _providerId.firstMatch(item.id);
    final localId = parsedId == null
        ? null
        : 'film2media:${parsedId[1]}:${parsedId[2]}';
    final recent = _recentSearch[localId];
    if (recent != null &&
        Film2MediaAccount.isSiteOrigin(account.siteOrigin, recent.page)) {
      return recent;
    }
    final results = await _searchTitles(item.title.trim());
    if (localId != null) {
      final exact = results
          .where((result) => result.item.id == localId)
          .firstOrNull;
      if (exact != null) return exact;
    } else {
      final matched = matchTitle(item, results.map((result) => result.item));
      if (matched != null) {
        return results.firstWhere(
          (result) => result.item.id == matched.item.id,
        );
      }
      final imdb = item.imdbId;
      if (imdb != null) {
        final byImdb = (await _searchTitles(imdb))
            .where(
              (result) =>
                  result.item.kind == item.kind && result.item.imdbId == imdb,
            )
            .toList();
        if (byImdb.length == 1) return byImdb.single;
      }
    }
    throw const ContentSourceFailure.notFound(
      'Film2Media has no matching title.',
    );
  }

  @override
  Future<void> dispose() async {}

  /// Pure parser exposed for fixture tests. Actor/term records are discarded.
  static List<MediaItem> parseSearchResults(String body, Uri origin) =>
      List<MediaItem>.unmodifiable(
        _parseResults(body, origin).map((entry) => entry.item),
      );

  static final _providerId = RegExp(
    r'^film2media:(movie|series):([A-Za-z0-9_-]+)(?::s(\d+)e(\d+))?$',
  );
  static final _imdbPattern = RegExp(r'^tt\d+$');

  static List<_Film2MediaTitle> _parseResults(String body, Uri origin) {
    Object? decoded;
    try {
      decoded = jsonDecode(body);
    } on FormatException catch (error) {
      throw ContentSourceFailure.invalidResponse(error);
    }
    if (decoded is! List) throw const ContentSourceFailure.invalidResponse();
    final titles = <_Film2MediaTitle>[];
    final seen = <String>{};
    for (final row in decoded) {
      if (row is! Map) continue;
      final type = row['type']?.toString();
      final kind = switch (type) {
        'post' => 'movie',
        'series' => 'series',
        _ => null,
      };
      final rawId = (row['post_id'] ?? row['id'])?.toString().trim();
      final rawTitle = row['title']?.toString() ?? '';
      final url = row['url']?.toString();
      if (kind == null ||
          rawId == null ||
          rawId.isEmpty ||
          rawTitle.isEmpty ||
          url == null ||
          url.isEmpty) {
        continue;
      }
      final id = 'film2media:$kind:$rawId';
      if (!seen.add(id)) continue;
      final page = origin.resolve(url);
      if (!Film2MediaAccount.isSiteOrigin(origin, page)) continue;
      final title = (html.parseFragment(rawTitle).text ?? '').trim();
      if (title.isEmpty) continue;
      final imdbRaw = row['imdb_id']?.toString().trim();
      final imdb = imdbRaw != null && _imdbPattern.hasMatch(imdbRaw)
          ? imdbRaw
          : null;
      final year = int.tryParse(row['year']?.toString() ?? '');
      titles.add(
        _Film2MediaTitle(
          MediaItem(
            id: id,
            title: title,
            kind: kind == 'movie' ? MediaKind.movie : MediaKind.episode,
            imdbId: imdb,
            year: year,
          ),
          page,
        ),
      );
    }
    return titles;
  }

  static String? _pageImdb(dynamic document) {
    for (final anchor in document.querySelectorAll(
      'a[href*="imdb.com/title/tt"]',
    )) {
      final match = RegExp(r'(tt\d+)')
          .firstMatch(anchor.attributes['href'] ?? '');
      if (match != null) return match[1];
    }
    return null;
  }

  /// Pure detail-page parser used to validate fixture-backed download rows.
  static List<SourceSpec> parseDownloadOptions(
    String body, {
    required Uri origin,
    required String id,
    required bool series,
    required int? season,
    required int? episode,
  }) => _parseDownloads(
    html.parse(body),
    origin: origin,
    id: id,
    series: series,
    season: season,
    episode: episode,
  );

  static List<SourceSpec> _parseDownloads(
    dynamic document, {
    required Uri origin,
    required String id,
    required bool series,
    required int? season,
    required int? episode,
  }) {
    final anchors = series
        ? document.querySelectorAll('.series-downloaditems a.btn-default[href]')
        : document.querySelectorAll('.download-list a.btn-download[href]');
    final specs = <SourceSpec>[];
    var index = 0;
    for (final anchor in anchors) {
      final href = (anchor.attributes['href'] as String?)?.trim();
      if (href == null || href.isEmpty) continue;
      final uri = origin.resolve(href);
      if (uri.scheme != 'https' || uri.userInfo.isNotEmpty) continue;
      final filename = uri.pathSegments.lastOrNull;
      // The movie rows also have web player, subtitle, and copy controls with
      // this same CSS class. The real download link identifies the media file.
      if (filename == null ||
          !_mediaFile.hasMatch(filename) ||
          uri.queryParameters.containsKey('playit')) {
        continue;
      }
      final context = [
        anchor.text,
        anchor.parent?.text,
        anchor.parent?.parent?.text,
      ].whereType<String>().join(' ').replaceAll(RegExp(r'\s+'), ' ').trim();
      final episodePattern = RegExp(
        r's(\d{1,2})e(\d{1,2})',
        caseSensitive: false,
      );
      final episodeTag =
          episodePattern.firstMatch(filename) ??
          episodePattern.firstMatch(context);
      if (series) {
        var seasonContainer = anchor.parent;
        while (seasonContainer != null &&
            !seasonContainer.classes.contains('download-season')) {
          seasonContainer = seasonContainer.parent;
        }
        final seasonHeading =
            seasonContainer?.querySelector('[data-bs-target]')?.text ?? '';
        final seasonTag = RegExp(
          r'(?:season|فصل)\s*0*(\d+)',
          caseSensitive: false,
        ).firstMatch(seasonHeading);
        final buttonEpisode = RegExp(
          r'(?:episode|ep|قسمت)\s*0*(\d+)',
          caseSensitive: false,
        ).firstMatch(context);
        final linkedSeason = episodeTag != null
            ? int.tryParse(episodeTag[1]!)
            : int.tryParse(seasonTag?.group(1) ?? '');
        final linkedEpisode = episodeTag != null
            ? int.tryParse(episodeTag[2]!)
            : int.tryParse(buttonEpisode?.group(1) ?? '');
        if (linkedSeason != season || linkedEpisode != episode) continue;
      }
      final quality = RegExp(
        r'(2160|1440|1080|720|480|360)p',
        caseSensitive: false,
      ).firstMatch(context)?.group(0)?.toLowerCase();
      final audioOnly = filename.toLowerCase().endsWith('.mka');
      final label = context.isEmpty ? (quality ?? 'Download') : context;
      final stableKey = <String>[
        'direct',
        id,
        season?.toString() ?? '0',
        episode?.toString() ?? '0',
        quality ?? 'audio',
        '$index',
      ].join(':');
      specs.add(
        SourceSpec(
          kind: SourceKind.httpUrl,
          uri: uri,
          headers: const {},
          label: audioOnly ? 'Audio · $label' : label,
          quality: audioOnly ? null : quality,
          fileHint: filename,
          seasonNumber: series ? season : null,
          episodeNumber: series ? episode : null,
          cacheKey: stableKey,
        ),
      );
      index++;
    }
    return specs;
  }

  static final _mediaFile = RegExp(
    r'\.(mkv|mp4|webm|m4v|mov|avi|ts|mka)$',
    caseSensitive: false,
  );
}

class _Film2MediaTitle {
  const _Film2MediaTitle(this.item, this.page);
  final MediaItem item;
  final Uri page;
}
