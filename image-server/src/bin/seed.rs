/// Imports images from a source directory into the image-server data store.
///
/// Usage:
///   seed [--data-dir <path>] [--images-dir <path>]
///
/// Defaults:
///   --data-dir    data
///   --images-dir  ../static/img
///
/// Tags are derived automatically from the file stem (underscores → spaces,
/// split into individual words). Images inside a sub-directory also receive
/// that sub-directory's name as a tag and are added to a matching virtual
/// directory. Already-imported files (same original path) are skipped.

use anyhow::Result;
use image_server::storage::ImageStore;
use std::path::Path;
use tokio::fs;

#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let data_dir = flag_value(&args, "--data-dir").unwrap_or_else(|| "data".into());
    let images_dir = flag_value(&args, "--images-dir").unwrap_or_else(|| "../static/img".into());

    let store = ImageStore::new(&data_dir).await?;
    seed(&store, Path::new(&images_dir)).await?;
    println!("Done.");
    Ok(())
}

fn flag_value(args: &[String], flag: &str) -> Option<String> {
    args.windows(2)
        .find(|w| w[0] == flag)
        .map(|w| w[1].clone())
}

async fn seed(store: &ImageStore, root: &Path) -> Result<()> {
    let mut stack = vec![root.to_path_buf()];

    while let Some(dir) = stack.pop() {
        let mut entries = fs::read_dir(&dir).await?;
        while let Some(entry) = entries.next_entry().await? {
            let path = entry.path();
            if path.is_dir() {
                stack.push(path);
                continue;
            }
            if let Some(ext) = path.extension().and_then(|e| e.to_str()) {
                if !is_image_ext(ext) {
                    continue;
                }
            } else {
                continue;
            }

            import_image(store, &path, root).await?;
        }
    }

    Ok(())
}

async fn import_image(store: &ImageStore, path: &Path, root: &Path) -> Result<()> {
    let rel = path.strip_prefix(root).unwrap_or(path);
    let filename = path
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("image");
    let stem = path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or(filename);
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("jpg")
        .to_lowercase();

    let content_type = mime_for_ext(&ext);
    let data = fs::read(path).await?;

    let record = store.save_image(&data, filename, content_type).await?;

    // Derive tags from file stem: "red_onions" → ["red", "onions"]
    let mut tags: Vec<String> = stem
        .split(['_', '-', ' '])
        .filter(|t| !t.is_empty())
        .map(|t| t.to_lowercase())
        .collect();

    // Sub-directory becomes a tag and a virtual directory
    let subdir = rel.parent().and_then(|p| {
        if p == Path::new("") {
            None
        } else {
            p.to_str().map(str::to_string)
        }
    });

    if let Some(ref dir_name) = subdir {
        tags.push(dir_name.clone());
    }

    tags.dedup();
    store.add_tags(&record.id, &tags).await?;

    // Ensure virtual directory exists and add image to it
    let dir_name = subdir.as_deref().unwrap_or("misc");
    store.create_dir(dir_name).await?;
    store.add_to_dir(dir_name, &record.id).await?;

    println!(
        "  imported {:?}  id={} dir={} tags={:?}",
        rel, record.id, dir_name, tags
    );
    Ok(())
}

fn is_image_ext(ext: &str) -> bool {
    matches!(
        ext.to_lowercase().as_str(),
        "jpg" | "jpeg" | "png" | "gif" | "webp" | "bmp" | "tiff" | "tif"
    )
}

fn mime_for_ext(ext: &str) -> &'static str {
    match ext {
        "jpg" | "jpeg" => "image/jpeg",
        "png" => "image/png",
        "gif" => "image/gif",
        "webp" => "image/webp",
        "bmp" => "image/bmp",
        "tiff" | "tif" => "image/tiff",
        _ => "application/octet-stream",
    }
}
