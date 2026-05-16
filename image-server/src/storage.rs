use anyhow::Result;
use parking_lot::RwLock;
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::path::PathBuf;
use tokio::fs;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ImageRecord {
    pub id: String,
    pub filename: String,
    pub content_type: String,
    pub size: u64,
    pub tags: HashSet<String>,
}

#[derive(Debug, Default, Serialize, Deserialize)]
struct Metadata {
    images: HashMap<String, ImageRecord>,
    directories: HashMap<String, Vec<String>>,
    tag_index: HashMap<String, HashSet<String>>,
}

pub struct ImageStore {
    images_dir: PathBuf,
    meta_path: PathBuf,
    meta: RwLock<Metadata>,
}

impl ImageStore {
    pub async fn new(data_dir: &str) -> Result<Self> {
        let base = PathBuf::from(data_dir);
        let images_dir = base.join("images");
        let meta_path = base.join("metadata.json");

        fs::create_dir_all(&images_dir).await?;

        let meta = if meta_path.exists() {
            let data = fs::read_to_string(&meta_path).await?;
            serde_json::from_str(&data).unwrap_or_default()
        } else {
            Metadata::default()
        };

        Ok(Self {
            images_dir,
            meta_path,
            meta: RwLock::new(meta),
        })
    }

    pub async fn save_image(&self, data: &[u8], filename: &str, content_type: &str) -> Result<ImageRecord> {
        let id = Uuid::new_v4().to_string();
        let ext = std::path::Path::new(filename)
            .extension()
            .and_then(|e| e.to_str())
            .unwrap_or("jpg");
        let stored_name = format!("{}.{}", id, ext);
        let path = self.images_dir.join(&stored_name);

        fs::write(&path, data).await?;

        let record = ImageRecord {
            id: id.clone(),
            filename: stored_name,
            content_type: content_type.to_string(),
            size: data.len() as u64,
            tags: HashSet::new(),
        };

        self.meta.write().images.insert(id, record.clone());
        self.persist().await?;
        Ok(record)
    }

    pub fn get_image_record(&self, id: &str) -> Option<ImageRecord> {
        self.meta.read().images.get(id).cloned()
    }

    pub fn image_path(&self, record: &ImageRecord) -> PathBuf {
        self.images_dir.join(&record.filename)
    }

    pub fn list_images(&self) -> Vec<ImageRecord> {
        self.meta.read().images.values().cloned().collect()
    }

    pub async fn add_tags(&self, id: &str, tags: &[String]) -> Result<()> {
        {
            let mut meta = self.meta.write();
            if !meta.images.contains_key(id) {
                anyhow::bail!("image not found");
            }
            // Update tag sets separately to satisfy the borrow checker
            for tag in tags {
                meta.images.get_mut(id).unwrap().tags.insert(tag.clone());
                meta.tag_index.entry(tag.clone()).or_default().insert(id.to_string());
            }
        }
        self.persist().await
    }

    pub async fn remove_tag(&self, id: &str, tag: &str) -> Result<()> {
        {
            let mut meta = self.meta.write();
            if let Some(record) = meta.images.get_mut(id) {
                record.tags.remove(tag);
            }
            if let Some(set) = meta.tag_index.get_mut(tag) {
                set.remove(id);
            }
        }
        self.persist().await
    }

    pub fn search_by_tags(&self, tags: &[String]) -> Vec<ImageRecord> {
        let meta = self.meta.read();
        if tags.is_empty() {
            return meta.images.values().cloned().collect();
        }
        // Intersection: images that have ALL given tags
        let mut result_ids: Option<HashSet<String>> = None;
        for tag in tags {
            let ids = meta.tag_index.get(tag).cloned().unwrap_or_default();
            result_ids = Some(match result_ids {
                None => ids,
                Some(current) => current.intersection(&ids).cloned().collect(),
            });
        }
        result_ids
            .unwrap_or_default()
            .iter()
            .filter_map(|id| meta.images.get(id).cloned())
            .collect()
    }

    pub async fn create_dir(&self, name: &str) -> Result<()> {
        self.meta.write().directories.entry(name.to_string()).or_default();
        self.persist().await
    }

    pub fn list_dirs(&self) -> Vec<String> {
        self.meta.read().directories.keys().cloned().collect()
    }

    pub async fn add_to_dir(&self, dir: &str, image_id: &str) -> Result<()> {
        {
            let mut meta = self.meta.write();
            if !meta.images.contains_key(image_id) {
                anyhow::bail!("image not found");
            }
            let entries = meta.directories.get_mut(dir).ok_or_else(|| anyhow::anyhow!("directory not found"))?;
            if !entries.contains(&image_id.to_string()) {
                entries.push(image_id.to_string());
            }
        }
        self.persist().await
    }

    pub fn list_dir(&self, dir: &str) -> Option<Vec<ImageRecord>> {
        let meta = self.meta.read();
        let ids = meta.directories.get(dir)?;
        Some(ids.iter().filter_map(|id| meta.images.get(id).cloned()).collect())
    }

    async fn persist(&self) -> Result<()> {
        let json = serde_json::to_string_pretty(&*self.meta.read())?;
        fs::write(&self.meta_path, json).await?;
        Ok(())
    }
}
