---
license: cc-by-nc-4.0
task_categories:
- audio-classification
language:
- en
tags:
- deepfake
- fake_song_detection
- music
- transformer
- long_audio
- song_dataset
pretty_name: SONICS
size_categories:
- 10K<n<100K
---


<div align="center">
    <img src="https://i.postimg.cc/3Jx3yZ5b/real-vs-fake-sonics-w-logo.jpg" width="250">
</div>

<div align="center">
    <h1>SONICS: Synthetic Or Not - Identifying Counterfeit Songs</h1>
    <h3><span style="color:red;"><b>ICLR 2025 [Poster]</b></span></h3>
</div>


## 📌 Abstract

The recent surge in AI-generated songs presents exciting possibilities and challenges. These innovations necessitate the ability to distinguish between human-composed and synthetic songs to safeguard artistic integrity and protect human musical artistry. Existing research and datasets in fake song detection only focus on singing voice deepfake detection (SVDD), where the vocals are AI-generated
but the instrumental music is sourced from real songs. However, these approaches are inadequate for detecting contemporary end-to-end artificial songs where all components (vocals, music, lyrics, and style) could be AI-generated. Additionally, existing datasets lack music-lyrics diversity, long-duration songs, and open-access fake songs. To address these gaps, we introduce SONICS, a novel dataset
for end-to-end Synthetic Song Detection (SSD), comprising over 97k songs (4,751 hours) with over 49k synthetic songs from popular platforms like Suno and Udio. Furthermore, we highlight the importance of modeling long-range temporal dependencies in songs for effective authenticity detection, an aspect entirely overlooked in existing methods. To utilize long-range patterns, we introduce SpecTTTra, a novel architecture that significantly improves time and memory efficiency over conventional CNN and Transformer-based models. For long songs, our top-performing variant outperforms ViT by 8% in F1 score, is 38% faster, and uses 26% less memory, while also surpassing ConvNeXt with a 1% F1 score gain, 20% speed boost, and 67% memory reduction.

## 🔗 Links 

- 📄 [**Paper**](https://openreview.net/forum?id=PY7KSh29Z8)  
- 🎵 [**Dataset**](https://huggingface.co/datasets/awsaf49/sonics)  
- 🔬 [**ArXiv**](https://arxiv.org/abs/2408.14080)  
- 💻 [**GitHub**](https://github.com/awsaf49/sonics)


## 📂 Dataset

You can download the dataset either from **Hugging Face** or **Kaggle**.

### Download from Hugging Face:
```python
from huggingface_hub import snapshot_download

snapshot_download(repo_id="awsaf49/sonics", repo_type="dataset", local_dir="your_local_folder")
```

### Download from Kaggle:
First, set up the Kaggle API by following [this documentation](https://www.kaggle.com/docs/api).

Then, run:
```bash
kaggle datasets download -d awsaf49/sonics-dataset --unzip
```

### Folder Structure:
```
├── dataset
│   ├── fake_songs
│   │   └── yyy.mp3
│   ├── real_songs.csv
│   └── fake_songs.csv
```

> **Note:** This dataset contains **only fake songs**. For real songs, use the `youtube_id` from `real_songs.csv` to manually download them and place them inside `/dataset/real_songs/` folder.

### Usage
For usage kindly refer to the github repo [here](https://github.com/awsaf49/sonics).


## 📜 Metadata Properties

### `real_songs.csv`
| Column Name        | Description |
|--------------------|-------------|
| `id`          | Unique file ID |
| `filename`        | Name of the file |
| `title`          | Title of the song |
| `artist`        | Artist's name |
| `year`          | Release year |
| `lyrics`        | Lyrics of the song |
| `lyrics_features` | Text features of lyrics extracted by LLM |
| `duration`      | Total duration (seconds) |
| `youtube_id`    | YouTube ID of real song (not provided as mp3) |
| `label`         | "real" (all entries) |
| `artist_overlap` | Whether train/test split contains the same artist |
| `target`        | 0 (real songs) |
| `skip_time`     | Instrumental-only duration before vocals (seconds) |
| `no_vocal`      | Whether the song has vocals (`True/False`) |
| `split`         | train/test/valid split |

### `fake_songs.csv`
| Column Name     | Description |
|---------------|-------------|
| `id`          | Unique file ID |
| `filename`        | Name of the file |
| `title`          | Title of the song |
| `duration`      | Total duration (seconds) |
| `algorithm`   | Algorithm used for generation |
| `style`       | Characteristics of the song style |
| `source`      | Generated from Suno or Udio |
| `lyrics_features` | Text features of lyrics extracted by LLM |
| `topic`       | Song theme (e.g., Star Trek, Pokémon) |
| `genre`       | Song genre (e.g., salsa, grunge) |
| `mood`        | Mood of the song (e.g., mournful, tense) |
| `label`         | "full fake", "half fake", "mostly fake"|
| `target`        | 1 (fake songs) |
| `split`         | train/test/valid split |


## 📝 Citation

```bibtex
@inproceedings{rahman2024sonics,
        title={SONICS: Synthetic Or Not - Identifying Counterfeit Songs},
        author={Rahman, Md Awsafur and Hakim, Zaber Ibn Abdul and Sarker, Najibul Haque and Paul, Bishmoy and Fattah, Shaikh Anowarul},
        booktitle={International Conference on Learning Representations (ICLR)},
        year={2025},
      }
```

---

## 📜 License
This dataset is licensed under the **CC BY-NC 4.0** License. It is solely created for research purposes and should not be used for commercial purposes.