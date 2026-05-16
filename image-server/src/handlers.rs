use axum::{
    body::Body,
    extract::{Multipart, Path, Query, State},
    http::{header, HeaderMap, StatusCode},
    response::{Json, Response},
};
use bytes::Bytes;
use image::imageops::FilterType;
use serde::Deserialize;
use std::io::Cursor;

use crate::{
    cache::{CacheKey, CachedImage, FitMode, OutputFormat},
    error::AppError,
    metadata,
    AppState,
};

// ── Image serving ─────────────────────────────────────────────────────────────

#[derive(Deserialize)]
pub struct ResizeQuery {
    pub w: Option<u32>,
    pub h: Option<u32>,
    pub fit: Option<String>,
}

pub async fn get_image(
    State(state): State<AppState>,
    Path(id): Path<String>,
    Query(query): Query<ResizeQuery>,
    headers: HeaderMap,
) -> Result<Response, AppError> {
    let record = state.store.get_image_record(&id).ok_or(AppError::NotFound)?;

    let accept = headers
        .get(header::ACCEPT)
        .and_then(|v| v.to_str().ok())
        .unwrap_or("");
    let format = OutputFormat::from_accept(accept);
    let fit = FitMode::from_str(query.fit.as_deref().unwrap_or("contain"));

    let cache_key = CacheKey {
        id: id.clone(),
        width: query.w,
        height: query.h,
        fit: fit.clone(),
        format: format.clone(),
    };

    if let Some(cached) = state.cache.get(&cache_key) {
        return Ok(image_response(cached.data, cached.content_type));
    }

    let path = state.store.image_path(&record);
    let (w, h) = (query.w, query.h);
    let (fit_c, fmt_c) = (fit.clone(), format.clone());

    let (data, content_type) = tokio::task::spawn_blocking(move || {
        process_image(&path, w, h, &fit_c, &fmt_c)
    })
    .await
    .map_err(|e| AppError::Internal(anyhow::anyhow!("spawn_blocking panic: {e}")))??;

    let bytes = Bytes::from(data);
    state.cache.put(cache_key, CachedImage { data: bytes.clone(), content_type });
    Ok(image_response(bytes, content_type))
}

fn process_image(
    path: &std::path::Path,
    w: Option<u32>,
    h: Option<u32>,
    fit: &FitMode,
    format: &OutputFormat,
) -> Result<(Vec<u8>, &'static str), AppError> {
    let img = image::open(path)?;

    let img = match (w, h) {
        (None, None) => img,
        (Some(w), Some(h)) => match fit {
            FitMode::Cover => img.resize_to_fill(w, h, FilterType::Triangle),
            FitMode::Fill => img.resize_exact(w, h, FilterType::Triangle),
            FitMode::Contain => img.resize(w, h, FilterType::Triangle),
            FitMode::ScaleDown => {
                if img.width() > w || img.height() > h {
                    img.resize(w, h, FilterType::Triangle)
                } else {
                    img
                }
            }
        },
        (Some(w), None) => {
            let h = (img.height() as f64 * w as f64 / img.width() as f64).round() as u32;
            img.resize(w, h.max(1), FilterType::Triangle)
        }
        (None, Some(h)) => {
            let w = (img.width() as f64 * h as f64 / img.height() as f64).round() as u32;
            img.resize(w.max(1), h, FilterType::Triangle)
        }
    };

    let mut buf = Cursor::new(Vec::new());
    img.write_to(&mut buf, format.image_format())?;
    Ok((buf.into_inner(), format.content_type()))
}

fn image_response(data: Bytes, content_type: &'static str) -> Response {
    Response::builder()
        .status(StatusCode::OK)
        .header(header::CONTENT_TYPE, content_type)
        .header(header::CACHE_CONTROL, "public, max-age=31536000, immutable")
        .body(Body::from(data))
        .unwrap()
}

// ── Metadata ──────────────────────────────────────────────────────────────────

pub async fn get_meta(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<serde_json::Value>, AppError> {
    let record = state.store.get_image_record(&id).ok_or(AppError::NotFound)?;
    let path = state.store.image_path(&record);

    let meta = tokio::task::spawn_blocking(move || metadata::read_metadata(&path))
        .await
        .map_err(|e| AppError::Internal(anyhow::anyhow!("spawn_blocking panic: {e}")))?
        .map_err(AppError::Internal)?;

    Ok(Json(serde_json::json!({
        "id": record.id,
        "filename": record.filename,
        "content_type": record.content_type,
        "size": record.size,
        "tags": record.tags,
        "meta": meta,
    })))
}

// ── Upload ────────────────────────────────────────────────────────────────────

pub async fn upload_image(
    State(state): State<AppState>,
    mut multipart: Multipart,
) -> Result<(StatusCode, Json<serde_json::Value>), AppError> {
    while let Some(field) = multipart
        .next_field()
        .await
        .map_err(|e| AppError::BadRequest(e.to_string()))?
    {
        let name = field.name().unwrap_or("").to_string();
        if name == "image" || name == "file" {
            let filename = field.file_name().unwrap_or("upload.jpg").to_string();
            let content_type = field
                .content_type()
                .unwrap_or("image/jpeg")
                .to_string();
            let data = field.bytes().await.map_err(|e| AppError::BadRequest(e.to_string()))?;

            let record = state
                .store
                .save_image(&data, &filename, &content_type)
                .await
                .map_err(AppError::Internal)?;

            return Ok((
                StatusCode::CREATED,
                Json(serde_json::json!({
                    "id": record.id,
                    "filename": record.filename,
                    "content_type": record.content_type,
                    "size": record.size,
                })),
            ));
        }
    }
    Err(AppError::BadRequest("missing `image` or `file` field in multipart body".into()))
}

// ── Listing ───────────────────────────────────────────────────────────────────

pub async fn list_images(
    State(state): State<AppState>,
) -> Json<serde_json::Value> {
    Json(serde_json::json!({ "images": state.store.list_images() }))
}

// ── Tags ──────────────────────────────────────────────────────────────────────

#[derive(Deserialize)]
pub struct TagsBody {
    pub tags: Vec<String>,
}

pub async fn add_tags(
    State(state): State<AppState>,
    Path(id): Path<String>,
    Json(body): Json<TagsBody>,
) -> Result<StatusCode, AppError> {
    state.store.add_tags(&id, &body.tags).await.map_err(AppError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

pub async fn remove_tag(
    State(state): State<AppState>,
    Path((id, tag)): Path<(String, String)>,
) -> Result<StatusCode, AppError> {
    state.store.remove_tag(&id, &tag).await.map_err(AppError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

// ── Search ────────────────────────────────────────────────────────────────────

#[derive(Deserialize)]
pub struct SearchQuery {
    // comma-separated tags, e.g. ?tags=organic,local
    pub tags: Option<String>,
}

pub async fn search_images(
    State(state): State<AppState>,
    Query(query): Query<SearchQuery>,
) -> Json<serde_json::Value> {
    let tags: Vec<String> = query
        .tags
        .unwrap_or_default()
        .split(',')
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(String::from)
        .collect();

    let images = state.store.search_by_tags(&tags);
    Json(serde_json::json!({ "images": images }))
}

// ── Virtual directories ───────────────────────────────────────────────────────

#[derive(Deserialize)]
pub struct CreateDirBody {
    pub name: String,
}

pub async fn create_dir(
    State(state): State<AppState>,
    Json(body): Json<CreateDirBody>,
) -> Result<StatusCode, AppError> {
    state.store.create_dir(&body.name).await.map_err(AppError::Internal)?;
    Ok(StatusCode::CREATED)
}

pub async fn list_dirs(
    State(state): State<AppState>,
) -> Json<serde_json::Value> {
    Json(serde_json::json!({ "directories": state.store.list_dirs() }))
}

pub async fn list_dir(
    State(state): State<AppState>,
    Path(dir): Path<String>,
) -> Result<Json<serde_json::Value>, AppError> {
    let images = state.store.list_dir(&dir).ok_or(AppError::NotFound)?;
    Ok(Json(serde_json::json!({ "dir": dir, "images": images })))
}

pub async fn add_to_dir(
    State(state): State<AppState>,
    Path((dir, id)): Path<(String, String)>,
) -> Result<StatusCode, AppError> {
    state
        .store
        .add_to_dir(&dir, &id)
        .await
        .map_err(AppError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
