use bytes::Bytes;
use lru::LruCache;
use parking_lot::Mutex;
use sha2::{Digest, Sha256};
use std::num::NonZeroUsize;
use std::path::PathBuf;

#[derive(Debug, Clone, Hash, Eq, PartialEq)]
pub struct CacheKey {
    pub id: String,
    pub width: Option<u32>,
    pub height: Option<u32>,
    pub fit: FitMode,
    pub format: OutputFormat,
}

#[derive(Debug, Clone, Hash, Eq, PartialEq)]
pub enum FitMode {
    Cover,
    Contain,
    Fill,
    ScaleDown,
}

impl FitMode {
    pub fn from_str(s: &str) -> Self {
        match s {
            "cover" => FitMode::Cover,
            "fill" => FitMode::Fill,
            "scale-down" => FitMode::ScaleDown,
            _ => FitMode::Contain,
        }
    }
}

#[derive(Debug, Clone, Hash, Eq, PartialEq)]
pub enum OutputFormat {
    Jpeg,
    Png,
    WebP,
}

impl OutputFormat {
    pub fn from_accept(accept: &str) -> Self {
        if accept.contains("image/webp") {
            OutputFormat::WebP
        } else if accept.contains("image/png") {
            OutputFormat::Png
        } else {
            OutputFormat::Jpeg
        }
    }

    pub fn content_type(&self) -> &'static str {
        match self {
            OutputFormat::Jpeg => "image/jpeg",
            OutputFormat::Png => "image/png",
            OutputFormat::WebP => "image/webp",
        }
    }

    pub fn extension(&self) -> &'static str {
        match self {
            OutputFormat::Jpeg => "jpg",
            OutputFormat::Png => "png",
            OutputFormat::WebP => "webp",
        }
    }

    pub fn image_format(&self) -> image::ImageFormat {
        match self {
            OutputFormat::Jpeg => image::ImageFormat::Jpeg,
            OutputFormat::Png => image::ImageFormat::Png,
            OutputFormat::WebP => image::ImageFormat::WebP,
        }
    }
}

#[derive(Clone)]
pub struct CachedImage {
    pub data: Bytes,
    pub content_type: &'static str,
}

pub struct ImageCache {
    lru: Mutex<LruCache<CacheKey, CachedImage>>,
    disk_dir: PathBuf,
}

impl ImageCache {
    pub fn new(capacity: usize, data_dir: &str) -> Self {
        let disk_dir = PathBuf::from(data_dir).join("cache");
        std::fs::create_dir_all(&disk_dir).ok();
        Self {
            lru: Mutex::new(LruCache::new(NonZeroUsize::new(capacity).unwrap())),
            disk_dir,
        }
    }

    pub fn get(&self, key: &CacheKey) -> Option<CachedImage> {
        if let Some(cached) = self.lru.lock().get(key).cloned() {
            return Some(cached);
        }
        let path = self.disk_path(key);
        if path.exists() {
            let data = std::fs::read(&path).ok()?;
            let cached = CachedImage {
                data: Bytes::from(data),
                content_type: key.format.content_type(),
            };
            self.lru.lock().put(key.clone(), cached.clone());
            return Some(cached);
        }
        None
    }

    pub fn put(&self, key: CacheKey, image: CachedImage) {
        let path = self.disk_path(&key);
        std::fs::write(&path, &image.data).ok();
        self.lru.lock().put(key, image);
    }

    fn disk_path(&self, key: &CacheKey) -> PathBuf {
        let mut hasher = Sha256::new();
        hasher.update(key.id.as_bytes());
        hasher.update(key.width.unwrap_or(0).to_le_bytes());
        hasher.update(key.height.unwrap_or(0).to_le_bytes());
        hasher.update(format!("{:?}{:?}", key.fit, key.format).as_bytes());
        let hash = hex::encode(hasher.finalize());
        self.disk_dir.join(format!("{}.{}", hash, key.format.extension()))
    }
}
