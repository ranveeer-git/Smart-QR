(() => {
  const panel = document.getElementById('dualCamera');
  const videos = [...panel.querySelectorAll('video')];
  const inputs = [...panel.querySelectorAll('input[type=file]')];
  const open = document.getElementById('openCameras');
  const capture = document.getElementById('captureBoth');
  const views = document.getElementById('cameraViews');
  const preview = document.getElementById('cameraPreview');
  const status = document.getElementById('cameraStatus');
  const submit = document.getElementById('submitBtn');
  const unsupported = 'Both cameras must work at the same time. Try another device or ask your teacher for a single-photo session.';
  let attempt = 0;
  let startupTimer;

  function stopCameras() {
    attempt++;
    clearTimeout(startupTimer);
    for (const video of videos) {
      video.srcObject?.getTracks().forEach(track => track.stop());
      video.srcObject = null;
    }
    views.hidden = true;
    capture.hidden = true;
    open.disabled = false;
  }

  function ready(video) {
    const track = video.srcObject?.getVideoTracks()[0];
    return track?.readyState === 'live' && !track.muted &&
      video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.videoWidth > 0;
  }

  function fail(message) {
    stopCameras();
    status.textContent = message;
  }

  open.addEventListener('click', async () => {
    stopCameras();
    const current = attempt;
    if (!navigator.mediaDevices?.getUserMedia) {
      return fail('Open this page over HTTPS in a browser with camera access.');
    }
    open.disabled = true;
    submit.disabled = true;
    inputs.forEach(input => { input.value = ''; });
    preview.hidden = true;
    views.hidden = false;
    status.textContent = 'Allow camera access to see both views.';
    try {
      for (const [index, facing] of ['user', 'environment'].entries()) {
        if (index) startupTimer = setTimeout(() => fail(unsupported), 15000);
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: false, video: { facingMode: { exact: facing } }
        });
        if (current !== attempt) {
          stream.getTracks().forEach(track => track.stop());
          return;
        }
        clearTimeout(startupTimer);
        const video = videos[index];
        video.srcObject = stream;
        const track = stream.getVideoTracks()[0];
        track.addEventListener('ended', () => {
          if (current === attempt) fail(unsupported);
        });
        const settings = track.getSettings();
        if (settings.facingMode && settings.facingMode !== facing) return fail(unsupported);
        if (index && settings.deviceId) {
          const frontTrack = videos[0].srcObject.getVideoTracks()[0];
          if (settings.deviceId === frontTrack.getSettings().deviceId) return fail(unsupported);
        }
        startupTimer = setTimeout(() => {
          if (current === attempt) fail(unsupported);
        }, 15000);
        await video.play();
        if (current !== attempt) return;
        clearTimeout(startupTimer);
      }
      if (!videos.every(ready)) return fail(unsupported);
      capture.disabled = false;
      capture.hidden = false;
      status.textContent = 'Check both views, then capture.';
    } catch (error) {
      if (current === attempt) fail(error.name === 'NotAllowedError'
        ? 'Allow camera access in your browser, then open both cameras again.' : unsupported);
    }
  });

  function snapshot(video) {
    const frame = document.createElement('canvas');
    const scale = Math.min(1, 960 / Math.max(video.videoWidth, video.videoHeight));
    frame.width = Math.max(1, Math.round(video.videoWidth * scale));
    frame.height = Math.max(1, Math.round(video.videoHeight * scale));
    frame.getContext('2d').drawImage(video, 0, 0, frame.width, frame.height);
    return frame;
  }

  capture.addEventListener('click', async () => {
    if (!videos.every(ready)) return fail(unsupported);
    capture.disabled = true;
    const current = attempt;
    try {
      // Sample both live streams in the same click, before encoding either frame.
      const frames = videos.map(snapshot);
      const blobs = await Promise.all(frames.map(frame => new Promise(resolve =>
        frame.toBlob(resolve, 'image/jpeg', 0.9))));
      if (current !== attempt) return;
      const files = blobs.map((blob, index) => {
        if (!blob) throw new Error('Image encoding failed');
        const transfer = new DataTransfer();
        transfer.items.add(new File([blob], inputs[index].name + '.jpg', { type: 'image/jpeg' }));
        return transfer.files;
      });
      inputs.forEach((input, index) => { input.files = files[index]; });
      preview.width = frames[0].width + frames[1].width;
      preview.height = Math.max(frames[0].height, frames[1].height);
      const context = preview.getContext('2d');
      context.fillRect(0, 0, preview.width, preview.height);
      frames.forEach((frame, index) => context.drawImage(frame, index ? frames[0].width : 0,
        Math.floor((preview.height - frame.height) / 2)));
      preview.hidden = false;
      submit.disabled = false;
      open.textContent = 'Retake photo';
      status.textContent = 'Both views are ready to submit.';
      stopCameras();
    } catch {
      fail('The photo could not be saved. Open both cameras and try again.');
    }
  });

  window.addEventListener('pagehide', stopCameras);
})();
