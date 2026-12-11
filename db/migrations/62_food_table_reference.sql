-- Đưa Bảng thành phần thực phẩm VN (2007) vào Kho bài viết dạng LIÊN KẾT: chỉ có lời giới thiệu do
-- nhóm tự viết và đường dẫn tới bản gốc, không chép nội dung tài liệu (tránh vi phạm bản quyền).
-- Không đặt approved_at vì chưa có chuyên gia duyệt. Đã xóa mềm thì không chèn lại.
INSERT INTO documents (id, category_id, title, source_url, source_name, language, summary, raw_text, status)
SELECT gen_random_uuid(),
       (SELECT id FROM doc_categories WHERE slug = 'huong-dan-dinh-duong'),
       'Bảng thành phần thực phẩm Việt Nam (2007)',
       'https://www.fao.org/fileadmin/templates/food_composition/documents/pdf/VTN_FCT_2007.pdf',
       'Viện Dinh dưỡng (Bộ Y tế)',
       'vi',
       'Tài liệu gốc về thành phần dinh dưỡng của thực phẩm Việt Nam. HealthyRoute chỉ dẫn liên kết, bạn đọc trực tiếp bản gốc trên trang FAO.',
       E'## Tóm tắt\n\nBảng gồm 526 thực phẩm chia 14 nhóm, cung cấp số liệu của 86 chất dinh dưỡng trên 100 g phần ăn được, kèm tỷ lệ thải bỏ. Số liệu kế thừa Bảng thành phần dinh dưỡng thực phẩm Việt Nam năm 2000 và bổ sung từ phân tích của Viện Dinh dưỡng cùng một số cơ sở dữ liệu quốc tế.\n\n## Tên sách và tác giả\n\nBảng thành phần thực phẩm Việt Nam (Vietnamese Food Composition Table). Viện Dinh dưỡng, Bộ Y tế. Nhà xuất bản Y học, 2007. Chỉ đạo biên soạn: PGS.TS. Nguyễn Công Khẩn, PGS.TS. Hà Thị Anh Đào. Ban biên soạn: Nguyễn Công Khẩn, Nguyễn Thị Lâm, Hà Thị Anh Đào, Lê Hồng Dũng (thư ký), Lê Bạch Mai, Nguyễn Văn Sĩ.\n\n## HealthyRoute dùng gì\n\nApp trích năng lượng và một số chất dinh dưỡng chính của 526 thực phẩm, kèm số trang để tra lại. Số liệu nhập vào app chưa được chuyên gia đối chiếu.\n\n## Đọc bản gốc\n\nBấm "Mở tài liệu gốc" để xem toàn văn (PDF) tại trang của FAO. Bản quyền thuộc đơn vị phát hành.',
       'APPROVED'
WHERE NOT EXISTS (
    SELECT 1 FROM documents
    WHERE source_url = 'https://www.fao.org/fileadmin/templates/food_composition/documents/pdf/VTN_FCT_2007.pdf'
);
