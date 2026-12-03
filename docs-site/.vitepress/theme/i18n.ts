import type { Router } from 'vitepress';

export const STORAGE_KEY_USER_LANG = 'cbnv_user_lang';

/**
 * 检测访客浏览器首选语言。
 * 若首选或支持列表中包含英文（en-XX），返回 'en'；
 * 若包含中文（zh-XX），返回 'zh'；
 * 无法识别（如法文、日文、德文等或其他未知语言）时，按需求严格默认为中文 'zh'。
 */
export function detectBrowserLanguage(): 'en' | 'zh' {
  if (typeof navigator === 'undefined') return 'zh';
  const langs =
    navigator.languages && navigator.languages.length
      ? navigator.languages
      : [navigator.language || (navigator as any).userLanguage || ''];

  for (const lang of langs) {
    if (!lang || typeof lang !== 'string') continue;
    const lower = lang.trim().toLowerCase();
    if (lower.startsWith('en')) return 'en';
    if (lower.startsWith('zh')) return 'zh';
  }
  return 'zh'; // 无法识别时默认为中文
}

/**
 * 判断指定路径是否属于英文语言分区。
 */
export function isEnglishPath(path: string): boolean {
  if (!path) return false;
  return path === '/en' || path === '/en/' || path.startsWith('/en/');
}

function stripLeadingSlashes(value: string): string {
  return value.replace(/^[/\\]+/, '');
}

function normalizeBase(base: string = '/'): string {
  const cleanBase = base.replace(/^[/\\]+|[/\\]+$/g, '');
  return cleanBase ? '/' + cleanBase + '/' : '/';
}

function toRelativePath(currentPath: string, normalizedBase: string): string | null {
  if (currentPath.startsWith(normalizedBase)) {
    return '/' + stripLeadingSlashes(currentPath.slice(normalizedBase.length));
  }
  const baseWithoutTrailingSlash = normalizedBase.slice(0, -1);
  if (baseWithoutTrailingSlash && currentPath === baseWithoutTrailingSlash) return '/';
  return null;
}

/**
 * 将相对路径在中文路径与英文路径之间转换。
 */
export function getTargetRedirectUrl(
  targetLang: 'en' | 'zh',
  currentPath: string,
  base: string = '/'
): string | null {
  const normalizedBase = normalizeBase(base);
  const relPath = toRelativePath(currentPath, normalizedBase);
  if (relPath === null) return null;

  const isEn = isEnglishPath(relPath);
  let targetRelPath = relPath;

  if (targetLang === 'en' && !isEn) {
    if (relPath === '/' || relPath === '/index.html' || relPath === '') {
      targetRelPath = '/en/';
    } else {
      const trimmed = stripLeadingSlashes(relPath);
      targetRelPath = trimmed ? '/en/' + trimmed : '/en/';
    }
  } else if (targetLang === 'zh' && isEn) {
    if (
      relPath === '/en' ||
      relPath === '/en/' ||
      relPath === '/en/index.html'
    ) {
      targetRelPath = '/';
    } else {
      const stripped = stripLeadingSlashes(
        relPath.replace(/^\/en(\/|$)/, '/')
      );
      targetRelPath = stripped ? '/' + stripped : '/';
    }
  } else {
    return null; // 无需重定向
  }

  targetRelPath = '/' + stripLeadingSlashes(targetRelPath);

  const basePrefix = normalizedBase.slice(0, -1);
  const search = typeof window !== 'undefined' ? window.location.search : '';
  const hash = typeof window !== 'undefined' ? window.location.hash : '';
  return basePrefix + targetRelPath + search + hash;
}

/**
 * 仅项目中立根首页按偏好选择语言；明确语言与文档深链尊重 URL。
 */
export function checkAndApplyLanguageRedirect(base: string = '/'): boolean {
  if (typeof window === 'undefined') return false;
  try {
    const currentPath = window.location.pathname;
    const relPath = toRelativePath(currentPath, normalizeBase(base));
    if (relPath === null) return false;
    if (relPath !== '/') {
      syncLanguageOnRoute(currentPath, base);
      return false;
    }
    const saved = localStorage.getItem(STORAGE_KEY_USER_LANG);
    let targetLang: 'en' | 'zh';
    if (saved === 'en' || saved === 'zh') {
      targetLang = saved;
    } else {
      // 首次访问：根据浏览器语言自动选择，无法识别默认为中文
      targetLang = detectBrowserLanguage();
      localStorage.setItem(STORAGE_KEY_USER_LANG, targetLang);
    }

    const redirectUrl = getTargetRedirectUrl(targetLang, currentPath, base);
    if (redirectUrl && redirectUrl !== currentPath) {
      const resolved = new URL(redirectUrl, window.location.origin);
      if (resolved.origin !== window.location.origin) {
        return false;
      }
      window.location.replace(resolved.href);
      return true;
    }
  } catch {
    // 捕获 localStorage 限制或异常
  }
  return false;
}

/**
 * 默认语言菜单保留锚点但不带查询参数；只补同项目对等语言页面遗漏的查询。
 * 仍由原路由器导航并调用既有钩子，普通导航和目标显式查询保持原样。
 */
export function setupLanguageRouteQuery(router: Router, base: string = '/'): void {
  if (typeof window === 'undefined') return;
  const previous = router.onBeforeRouteChange;
  router.onBeforeRouteChange = (to) => {
    let corrected: string | null = null;
    try {
      const current = new URL(window.location.href);
      const target = new URL(to, current);
      const prefix = normalizeBase(base);
      if (
        current.origin === target.origin &&
        current.pathname.startsWith(prefix) && target.pathname.startsWith(prefix) &&
        current.search && !target.search
      ) {
        const relative = '/' + current.pathname.slice(prefix.length);
        const counterpart = getTargetRedirectUrl(
          isEnglishPath(relative) ? 'zh' : 'en', current.pathname, base
        );
        if (counterpart && target.pathname === new URL(counterpart, current).pathname) {
          target.search = current.search;
          corrected = target.href;
        }
      }
    } catch {
      // 无法解析的目标仍交给原路由钩子处理。
    }
    if (corrected) return router.go(corrected).then(() => false);
    return previous?.call(router, to);
  };
}

let isListenerAttached = false;
let listenerBase = '/';

/**
 * 监听 VitePress 顶栏与移动端下拉菜单中的语言切换点击，持久化用户偏好。
 */
export function setupLanguageSwitcherListener(base: string = '/'): void {
  listenerBase = base;
  if (typeof document === 'undefined' || isListenerAttached) return;
  isListenerAttached = true;

  document.addEventListener(
    'click',
    (event) => {
      const target = event.target;
      if (!target || !(target instanceof Element)) return;
      const link = target.closest('a');
      if (!link) return;

      const inTranslationMenu = !!link.closest(
        '.VPNavBarTranslations, .VPNavScreenTranslations'
      );
      const hreflang = (
        link.getAttribute('hreflang') ||
        link.getAttribute('lang') ||
        ''
      ).toLowerCase();
      const href = (link.getAttribute('href') || '').trim();
      if (!href || href.startsWith('#')) return;

      if (
        inTranslationMenu ||
        hreflang.startsWith('en') ||
        hreflang.startsWith('zh')
      ) {
        try {
          const url = new URL(href, window.location.href);
          if (url.origin !== window.location.origin || toRelativePath(url.pathname, normalizeBase(listenerBase)) === null) return;
          const relPath = toRelativePath(url.pathname, normalizeBase(listenerBase))!;
          localStorage.setItem(STORAGE_KEY_USER_LANG, isEnglishPath(relPath) ? 'en' : 'zh');
        } catch {}
      }
    },
    true // capture 阶段触发，确保在路由跳转前写入
  );
}

/**
 * 路由变化时，若用户发生了跨语言分区跳转，同步更新本地偏好。
 */
export function syncLanguageOnRoute(
  currentPath: string,
  base: string = '/'
): 'en' | 'zh' | null {
  if (typeof window === 'undefined') return null;
  try {
    const relPath = toRelativePath(currentPath, normalizeBase(base));
    // 中立根由首次选择或菜单记录偏好，路由监听不能先覆写。
    if (relPath === null || relPath === '/') return null;
    const isEn = isEnglishPath(relPath);
    const expectedLang: 'en' | 'zh' = isEn ? 'en' : 'zh';
    const saved = localStorage.getItem(STORAGE_KEY_USER_LANG);
    if (saved !== expectedLang) {
      localStorage.setItem(STORAGE_KEY_USER_LANG, expectedLang);
    }
    return expectedLang;
  } catch {}
  return null;
}
