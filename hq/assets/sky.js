/* 在首帧前选择主题。只记住本浏览器的手动选择。 */
(function () {
  'use strict';
  // 文件预览直接由 CSS 读取字体。线上预加载首屏标题所需的两套字形。
  if (location.protocol === 'https:' || location.protocol === 'http:') {
    ['latin','han'].forEach(function (name) {
      var link = document.createElement('link');
      link.rel = 'preload';
      link.as = 'font';
      link.type = 'font/woff2';
      link.crossOrigin = 'anonymous';
      link.href = new URL('fonts/' + name + '.woff2', document.currentScript.src).href;
      document.head.append(link);
    });
  }
  var sky;
  try { sky = localStorage.getItem('waytoagi-cities-sky'); } catch (_) {}
  if (sky !== 'day' && sky !== 'night') {
    var hour = new Date(Date.now() + 8 * 3600000).getUTCHours();
    sky = hour < 6 || hour >= 18 ? 'night' : 'day';
  }
  document.documentElement.dataset.sky = sky;
  document.documentElement.classList.add('js');
  document.querySelector('meta[name="theme-color"]').content = sky === 'night' ? '#000000' : '#ffffff';
})();
