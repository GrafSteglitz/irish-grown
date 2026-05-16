pub mod cache;
pub mod error;
pub mod handlers;
pub mod metadata;
pub mod storage;

use cache::ImageCache;
use std::sync::Arc;
use storage::ImageStore;

#[derive(Clone)]
pub struct AppState {
    pub store: Arc<ImageStore>,
    pub cache: Arc<ImageCache>,
}
