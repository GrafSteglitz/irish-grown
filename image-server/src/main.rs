use image_server::{cache::ImageCache, handlers, storage::ImageStore, AppState};
use std::sync::Arc;
use tokio::net::TcpListener;
use tower_http::{cors::CorsLayer, trace::TraceLayer};
use tracing_subscriber::{layer::SubscriberExt, util::SubscriberInitExt};

#[tokio::main]
async fn main() {
    tracing_subscriber::registry()
        .with(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "image_server=debug,tower_http=debug".into()),
        )
        .with(tracing_subscriber::fmt::layer())
        .init();

    let data_dir = std::env::var("DATA_DIR").unwrap_or_else(|_| "data".into());
    let lru_capacity: usize = std::env::var("LRU_CAPACITY")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(500);

    let store = Arc::new(
        ImageStore::new(&data_dir)
            .await
            .expect("failed to initialise image store"),
    );
    let cache = Arc::new(ImageCache::new(lru_capacity, &data_dir));
    let state = AppState { store, cache };

    let app = axum::Router::new()
        .route("/images", axum::routing::get(handlers::list_images))
        .route("/images", axum::routing::post(handlers::upload_image))
        .route("/images/:id", axum::routing::get(handlers::get_image))
        .route("/images/:id/meta", axum::routing::get(handlers::get_meta))
        .route("/images/:id/tags", axum::routing::post(handlers::add_tags))
        .route(
            "/images/:id/tags/:tag",
            axum::routing::delete(handlers::remove_tag),
        )
        .route("/search", axum::routing::get(handlers::search_images))
        .route("/dirs", axum::routing::get(handlers::list_dirs))
        .route("/dirs", axum::routing::post(handlers::create_dir))
        .route("/dirs/:dir", axum::routing::get(handlers::list_dir))
        .route(
            "/dirs/:dir/images/:id",
            axum::routing::post(handlers::add_to_dir),
        )
        .layer(CorsLayer::permissive())
        .layer(TraceLayer::new_for_http())
        .with_state(state);

    let addr = std::env::var("BIND").unwrap_or_else(|_| "0.0.0.0:3001".into());
    tracing::info!("image-server listening on {addr}");
    let listener = TcpListener::bind(&addr).await.expect("bind failed");
    axum::serve(listener, app).await.unwrap();
}
