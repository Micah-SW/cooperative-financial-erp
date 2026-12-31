import { createWorker, OEM } from 'tesseract.js';

export async function scan(file: File) {
  if (file.size > 5_000_000) throw Error('Image exceeds 5 MB.');
  const image = await createImageBitmap(file);
  const pixels = image.width * image.height;
  image.close();
  if (pixels > 12_000_000) throw Error('Choose an image up to 12 megapixels.');
  const base = location.origin + '/ocr';
  let timer = 0;
  let expired = false;
  const deadline = new Promise<never>((_, reject) => {
    timer = window.setTimeout(() => {
      expired = true;
      reject(Error('Reading timed out. Try a smaller image or enter the invoice manually.'));
    }, 60000);
  });
  try {
    const loading = createWorker('eng', OEM.LSTM_ONLY, {
      workerPath: base + '/worker.js',
      workerBlobURL: false,
      corePath: base + '/core.js',
      langPath: base,
      cacheMethod: 'none',
      errorHandler: () => {},
    });
    void loading.then(worker => { if (expired) void worker.terminate(); }, () => {});
    const worker = await Promise.race([loading, deadline]);
    try {
      const { data } = await Promise.race([worker.recognize(file), deadline]);
      if (!data.text.trim() || data.text.length > 250000) throw Error('No usable text. Try a clearer crop.');
      return { text: data.text, confidence: data.confidence };
    } finally {
      await worker.terminate();
    }
  } finally {
    window.clearTimeout(timer);
  }
}
