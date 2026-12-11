(function () {
    const dataScript = document.getElementById("paragraphsDataJson");
    if (!dataScript) return;

    const paragraphsData = JSON.parse(dataScript.textContent || "[]");
    const dataMap = new Map(paragraphsData.map(item => [String(item.id), item]));
    const blocks = document.querySelectorAll(".paragraph-block");

    const sectionBadge = document.getElementById("detailSectionBadge");
    const aiScoreEl = document.getElementById("detailAiScore");
    const aiBarEl = document.getElementById("detailAiBar");
    const burstinessEl = document.getElementById("detailBurstiness");
    const ttrEl = document.getElementById("detailTtr");
    const outlierBadgeEl = document.getElementById("detailOutlierBadge");
    const simScoreEl = document.getElementById("detailSimScore");
    const simBarEl = document.getElementById("detailSimBar");
    const simSourceEl = document.getElementById("detailSimSource");
    const hiddenCountEl = document.getElementById("detailHiddenCount");
    const hiddenNoteEl = document.getElementById("detailHiddenNote");
    const editorialNoteEl = document.getElementById("detailEditorialNote");
    const flagReasonEl = document.getElementById("detailFlagReason");
    const watermarkTableWrapEl = document.getElementById("detailWatermarkTableWrap");

    function selectParagraph(block) {
        const paraId = block.getAttribute("data-para-id");
        const data = dataMap.get(paraId);
        if (!data) return;

        blocks.forEach(b => b.classList.remove("selected"));
        block.classList.add("selected");

        const evidencePanel = document.querySelector(".evidence-panel");
        if (evidencePanel) {
            evidencePanel.scrollTop = 0;
        }

        sectionBadge.textContent = paragraphsData.length === 1 ? data.section_name : data.order_no + ". " + data.section_name;

        if (data.is_reference) {
            aiScoreEl.textContent = "Hariç Tutuldu";
            aiBarEl.style.width = "0%";
            aiBarEl.className = "progress-fill";

            if (burstinessEl) burstinessEl.textContent = "-";
            if (ttrEl) ttrEl.textContent = "-";
            if (outlierBadgeEl) {
                outlierBadgeEl.textContent = "Analiz Dışı";
                outlierBadgeEl.className = "chip chip-neutral";
            }
            if (simScoreEl) simScoreEl.textContent = "Hariç Tutuldu";
            if (simBarEl) {
                simBarEl.style.width = "0%";
                simBarEl.className = "progress-fill info";
            }
            if (simSourceEl) simSourceEl.textContent = "Kaynakça bölümü benzerlik hesaplamasına dahil edilmedi.";

            hiddenCountEl.textContent = "0 karakter";
            hiddenNoteEl.textContent = "Kaynakça bölümü denetim kapsamı dışında bırakıldı.";

            if (editorialNoteEl) {
                editorialNoteEl.textContent = data.ai_editorial_note || data.flag_reason;
            }
            if (flagReasonEl) {
                flagReasonEl.textContent = data.flag_reason;
            }
            if (watermarkTableWrapEl) {
                watermarkTableWrapEl.innerHTML = "";
            }
            return;
        }

        aiScoreEl.textContent = "%" + data.ai_probability;
        aiBarEl.style.width = Math.min(100, data.ai_probability) + "%";
        aiBarEl.className = "progress-fill";
        if (data.ai_probability >= 70) {
            aiBarEl.classList.add("danger");
        } else if (data.ai_probability >= 45) {
            aiBarEl.classList.add("warning");
        }

        if (burstinessEl) {
            burstinessEl.textContent = data.burstiness_score !== undefined ? data.burstiness_score : "0.0";
        }
        if (ttrEl) {
            ttrEl.textContent = data.ttr_score !== undefined ? data.ttr_score : "0.0";
        }
        if (outlierBadgeEl) {
            if (data.is_style_outlier) {
                outlierBadgeEl.textContent = "Üslup Sapması (Outlier) Tespit Edildi";
                outlierBadgeEl.className = "chip chip-info";
            } else {
                outlierBadgeEl.textContent = "Makale Üslubu ile Uyumlu";
                outlierBadgeEl.className = "chip chip-success";
            }
        }

        const simScore = data.dergipark_similarity !== undefined ? data.dergipark_similarity : 0;
        if (simScoreEl) {
            simScoreEl.textContent = "%" + simScore;
        }
        if (simBarEl) {
            simBarEl.style.width = Math.min(100, simScore) + "%";
            simBarEl.className = "progress-fill info";
        }
        if (simSourceEl) {
            if (simScore >= 15 && data.matched_source_title) {
                simSourceEl.textContent = "Yüksek İstatistiksel Benzerlik — Eşleşen kaynak: " + data.matched_source_title;
            } else if (simScore > 0) {
                simSourceEl.textContent = "Eşik altı benzerlik; editoryal inceleme zorunlu değildir.";
            } else {
                simSourceEl.textContent = "Bu metinle eşleşen belge bulunamadı.";
            }
        }

        hiddenCountEl.textContent = data.hidden_char_count + " karakter";
        hiddenNoteEl.textContent = data.hidden_char_count > 0
            ? "Metinde sıfır genişlikli veya görünmez Unicode karakter dizisi tespit edildi."
            : "Görünmez Unicode karakteri saptanmadı.";

        if (editorialNoteEl) {
            editorialNoteEl.textContent = data.ai_editorial_note || data.flag_reason || "Ek editoryal gerekçe bulunmamaktadır.";
        }
        if (flagReasonEl) {
            flagReasonEl.textContent = data.flag_reason || "Ek işaretleme notu bulunmamaktadır.";
        }

        if (watermarkTableWrapEl) {
            if (data.watermark_details && data.watermark_details.length > 0) {
                const rowsHtml = data.watermark_details.map(item =>
                    "<tr><th>" + item.code + "</th><td>" + item.label + " (" + item.count + " adet)</td></tr>"
                ).join("");
                watermarkTableWrapEl.innerHTML = "<table class='forensic-table'><tbody>" + rowsHtml + "</tbody></table>";
            } else {
                watermarkTableWrapEl.innerHTML = "";
            }
        }
    }

    blocks.forEach(block => {
        block.addEventListener("click", () => selectParagraph(block));
        block.addEventListener("keydown", (e) => {
            if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                selectParagraph(block);
            }
        });
    });

    if (blocks.length > 0) {
        selectParagraph(blocks[0]);
    }
})();
