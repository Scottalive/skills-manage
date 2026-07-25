/**
 * ngrok free-tier browser warning bypass.
 * Include as the FIRST <script> in every HTML page:
 *   <script src="/static/js/ngrok-fix.js"></script>
 *   <script src="/static/js/login.js"></script>   <!-- page-specific JS -->
 *
 * ngrok free tier injects an interstitial "You are about to visit" page
 * that intercepts ALL requests from a new browser session. The bypass
 * header `ngrok-skip-browser-warning: true` must be on every request.
 *
 * This wrapper monkey-patches window.fetch() globally. Browsers CAN set
 * this header via fetch() — it's not a forbidden header.
 *
 * Limitation: does NOT fix initial HTML/CSS/JS asset loads (those are
 * <link>/<script> tags, not fetch()). The user must click "Visit Site"
 * once to load the first HTML page. After that, all API calls succeed.
 */
(function() {
  const _fetch = window.fetch;
  window.fetch = function(url, options) {
    options = options || {};
    options.headers = options.headers || {};
    if (options.headers instanceof Headers) {
      options.headers.set('ngrok-skip-browser-warning', 'true');
    } else {
      options.headers['ngrok-skip-browser-warning'] = 'true';
    }
    return _fetch.call(this, url, options);
  };
})();
