use anyhow::Result;
use serde::{Deserialize, Serialize};
use std::io::BufReader;
use std::path::Path;

#[derive(Debug, Serialize, Deserialize)]
pub struct ImageMeta {
    pub width: u32,
    pub height: u32,
    pub format: String,
    pub color_type: String,
    pub exif: Option<ExifData>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ExifData {
    pub fields: Vec<ExifField>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ExifField {
    pub tag: String,
    pub value: String,
}

pub fn read_metadata(path: &Path) -> Result<ImageMeta> {
    let img = image::open(path)?;
    let width = img.width();
    let height = img.height();
    let format = image::ImageFormat::from_path(path)
        .map(|f| format!("{:?}", f))
        .unwrap_or_else(|_| "unknown".into());
    let color_type = format!("{:?}", img.color());

    let exif = read_exif(path).ok();

    Ok(ImageMeta { width, height, format, color_type, exif })
}

fn read_exif(path: &Path) -> Result<ExifData> {
    let file = std::fs::File::open(path)?;
    let exif_reader = exif::Reader::new();
    let exif = exif_reader.read_from_container(&mut BufReader::new(file))?;

    let fields = exif
        .fields()
        .map(|f| ExifField {
            tag: f.tag.to_string(),
            value: f.display_value().with_unit(&exif).to_string(),
        })
        .collect();

    Ok(ExifData { fields })
}
