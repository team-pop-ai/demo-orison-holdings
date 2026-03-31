import io
import os
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

def extract_text_from_pdf(pdf_content):
    """Extract text from PDF bytes"""
    try:
        pdf_file = io.BytesIO(pdf_content)
        reader = PdfReader(pdf_file)
        
        text = ""
        for page_num, page in enumerate(reader.pages):
            page_text = page.extract_text()
            text += f"\n\n--- Page {page_num + 1} ---\n"
            text += page_text
        
        return text
    except Exception as e:
        raise Exception(f"PDF extraction failed: {str(e)}")

def generate_submission_doc(content, file_id):
    """Generate a PDF submission document"""
    try:
        os.makedirs("documents", exist_ok=True)
        filename = f"documents/submission_{file_id}.pdf"
        
        doc = SimpleDocTemplate(filename, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title = Paragraph("Insurance Submission Package", styles['Title'])
        story.append(title)
        story.append(Spacer(1, 0.2*inch))
        
        # Subtitle
        subtitle = Paragraph("Prepared by Orison Holdings Insurance", styles['Heading2'])
        story.append(subtitle)
        story.append(Spacer(1, 0.3*inch))
        
        # Content
        paragraphs = content.split('\n\n')
        for para in paragraphs:
            if para.strip():
                p = Paragraph(para.strip(), styles['Normal'])
                story.append(p)
                story.append(Spacer(1, 0.1*inch))
        
        doc.build(story)
        return filename
    except Exception as e:
        raise Exception(f"Document generation failed: {str(e)}")

def generate_proposal_doc(content, file_id):
    """Generate a PDF proposal document"""
    try:
        os.makedirs("documents", exist_ok=True)
        filename = f"documents/proposal_{file_id}.pdf"
        
        doc = SimpleDocTemplate(filename, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title = Paragraph("Insurance Coverage Proposal", styles['Title'])
        story.append(title)
        story.append(Spacer(1, 0.2*inch))
        
        # Subtitle
        subtitle = Paragraph("Orison Holdings Insurance Services", styles['Heading2'])
        story.append(subtitle)
        story.append(Spacer(1, 0.3*inch))
        
        # Content
        paragraphs = content.split('\n\n')
        for para in paragraphs:
            if para.strip():
                p = Paragraph(para.strip(), styles['Normal'])
                story.append(p)
                story.append(Spacer(1, 0.1*inch))
        
        doc.build(story)
        return filename
    except Exception as e:
        raise Exception(f"Document generation failed: {str(e)}")