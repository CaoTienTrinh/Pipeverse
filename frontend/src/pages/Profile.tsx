import { useState } from "react";
import { useSession } from "../contexts/Session";
import { Icon, heading, initials } from "../components/Common";
const profileTabs = [
  ["work", "Công việc"],
  ["basic", "Thông tin cơ bản"],
  ["contact", "Liên hệ"],
  ["education", "Học vấn"],
  ["family", "Gia đình"],
  ["history", "Quá trình làm việc"],
  ["experience", "Kinh nghiệm"],
];
const profileGroups: Record<string, [string, string[][]][]> = {
  work: [
    [
      "Hợp đồng & nơi làm việc",
      [
        ["company", "Công ty"],
        ["contractType", "Loại hợp đồng"],
        ["contractSigned", "Ngày ký hợp đồng", "date"],
        ["contractDuration", "Thời hạn hợp đồng"],
        ["workplace", "Địa điểm làm việc"],
      ],
    ],
    [
      "Vị trí công việc",
      [
        ["department", "Phòng ban"],
        ["jobTitle", "Chức danh"],
        ["position", "Chức vụ"],
      ],
    ],
  ],
  basic: [
    [
      "Thông tin cá nhân",
      [
        ["surname", "Họ"],
        ["middleName", "Chữ lót"],
        ["givenName", "Tên"],
        ["birthday", "Ngày tháng năm sinh", "date"],
        ["ethnicity", "Dân tộc"],
        ["religion", "Tôn giáo"],
        ["nationality", "Quốc tịch"],
        ["hometown", "Nguyên quán"],
        ["educationLevel", "Trình độ học vấn"],
        ["maritalStatus", "Tình trạng hôn nhân"],
      ],
    ],
    [
      "Giấy tờ định danh",
      [
        ["citizenId", "Căn cước công dân"],
        ["citizenIssued", "Ngày cấp căn cước công dân", "date"],
        ["citizenPlace", "Nơi cấp căn cước công dân"],
        ["passport", "Hộ chiếu"],
        ["passportIssued", "Ngày cấp hộ chiếu", "date"],
        ["passportPlace", "Nơi cấp hộ chiếu"],
      ],
    ],
    [
      "Thuế, ngân hàng & bảo hiểm",
      [
        ["taxId", "Mã số thuế"],
        ["bank", "Tên ngân hàng"],
        ["bankAccount", "Số tài khoản"],
        ["socialInsurance", "Số sổ BHXH"],
      ],
    ],
  ],
  contact: [
    [
      "Email & điện thoại",
      [
        ["employeeEmail", "Email nhân viên", "email"],
        ["companyEmail", "Email công ty", "email"],
        ["mobile", "Điện thoại di động", "tel"],
      ],
    ],
    [
      "Địa chỉ liên hệ",
      [
        ["permanentAddress", "Hộ khẩu thường trú"],
        ["temporaryAddress", "Địa chỉ tạm trú"],
      ],
    ],
    [
      "Người liên hệ khẩn cấp",
      [
        ["emergencyName", "Họ và tên người liên hệ"],
        ["emergencyRelation", "Vai trò / Mối quan hệ"],
        ["emergencyPhone", "Số điện thoại liên hệ khẩn cấp", "tel"],
      ],
    ],
  ],
};
const profileCollections: Record<
  string,
  { title: string; add: string; item: string; fields: string[][] }
> = {
  education: {
    title: "Trình độ học vấn",
    add: "Thêm học vấn",
    item: "Học vấn",
    fields: [
      ["level", "Trình độ học vấn"],
      ["qualification", "Chuyên môn"],
      ["major", "Chuyên ngành"],
      ["classification", "Loại tốt nghiệp"],
      ["certificate", "Chứng chỉ"],
      ["graduationDate", "Ngày tốt nghiệp", "date"],
      ["institution", "Nơi tốt nghiệp"],
    ],
  },
  family: {
    title: "Thông tin gia đình",
    add: "Thêm thành viên",
    item: "Thành viên",
    fields: [
      ["fullName", "Họ và tên"],
      ["relation", "Mối quan hệ"],
      ["birthday", "Ngày tháng năm sinh", "date"],
      ["occupation", "Nghề nghiệp"],
      ["phone", "Số điện thoại", "tel"],
      ["address", "Địa chỉ"],
      ["dependent", "Thông tin người phụ thuộc"],
    ],
  },
  history: {
    title: "Quá trình làm việc",
    add: "Thêm quá trình làm việc",
    item: "Quá trình làm việc",
    fields: [
      ["company", "Công ty"],
      ["department", "Phòng ban"],
      ["jobTitle", "Chức danh"],
      ["position", "Chức vụ"],
      ["from", "Từ ngày", "date"],
      ["to", "Đến ngày", "date"],
      ["workplace", "Địa điểm làm việc"],
      ["note", "Ghi chú"],
    ],
  },
  experience: {
    title: "Kinh nghiệm làm việc",
    add: "Thêm kinh nghiệm",
    item: "Kinh nghiệm",
    fields: [
      ["company", "Công ty / Đơn vị"],
      ["position", "Vị trí đảm nhiệm"],
      ["from", "Từ ngày", "date"],
      ["to", "Đến ngày", "date"],
      ["responsibility", "Công việc phụ trách"],
      ["achievement", "Kết quả / Thành tích"],
      ["skill", "Kỹ năng tích lũy"],
    ],
  },
};

type Row = Record<string, string>;
type Employee = { base: Row; files: string[]; records: Record<string, Row[]> };
export default function Profile({ active }: { active: boolean }) {
  const { user, update } = useSession(),
    admin = user.role === "ADMIN";
  const [employee, save] = useState<Employee>(() => ({
    base: { company: "VASHA Express", employeeEmail: user.email || "" },
    files: [],
    records: Object.fromEntries(
      Object.keys(profileCollections).map((k) => [k, [{}]]),
    ),
  }));
  const [draft, edit] = useState<Employee | null>(null);
  const [tab, setTab] = useState("work"),
    [message, notice] = useState("");
  if (!active) return null;
  const data = draft || employee,
    collection = profileCollections[tab];
  function change(fn: (copy: Employee) => void) {
    if (!admin) return;
    const copy = structuredClone(data);
    fn(copy);
    edit(copy);
    notice("");
  }
  function submit() {
    if (
      !draft ||
      !admin ||
      Array.from(
        document.querySelectorAll<HTMLInputElement>("[data-employee]"),
      ).some((field) => !field.reportValidity())
    )
      return;
    const name = ["surname", "middleName", "givenName"]
      .map((key) => draft.base[key]?.trim())
      .filter(Boolean)
      .join(" ");
    if (!name)
      return notice("Vui lòng bổ sung họ và tên trong mục Thông tin cơ bản.");
    save(draft);
    edit(null);
    update({
      ...user,
      name,
      email: draft.base.employeeEmail || draft.base.companyEmail || "",
    });
    notice("Đã cập nhật hồ sơ trong phiên này.");
  }
  function fields(schema: string[][], index?: number) {
    const row = index === undefined ? data.base : data.records[tab][index];
    return draft ? (
      <div className="va-employee-fields">
        {schema.map(([key, label, type = "text"]) => (
          <label key={key}>
            {label}
            <input
              type={type}
              data-employee={
                index === undefined ? key : tab + "." + index + "." + key
              }
              value={row[key] || ""}
              placeholder={"Nhập " + label.toLocaleLowerCase("vi")}
              autoComplete="off"
              onChange={(e) =>
                change((copy) => {
                  const item =
                    index === undefined ? copy.base : copy.records[tab][index];
                  item[key] = e.target.value;
                })
              }
            />
          </label>
        ))}
      </div>
    ) : (
      <dl className="va-employee-details">
        {schema.map(([key, label, type]) => (
          <div key={key}>
            <dt>{label}</dt>
            <dd>
              {!row[key] ? (
                <span className="va-unfilled">Chưa cập nhật</span>
              ) : type === "date" ? (
                row[key].split("-").reverse().join("/")
              ) : (
                row[key]
              )}
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return (
    <>
      {heading(
        "Hồ sơ cá nhân",
        "Thông tin nhân viên, công việc và quá trình làm việc.",
        admin &&
          (draft ? (
            <div className="va-actions">
              <button
                className="va-button"
                data-action="profileCancel"
                onClick={() => {
                  edit(null);
                  notice("Đã hủy chỉnh sửa. Hồ sơ trước đó được giữ nguyên.");
                }}
              >
                Hủy chỉnh sửa
              </button>
              <button
                className="va-button va-primary"
                data-action="profileSave"
                onClick={submit}
              >
                Lưu hồ sơ
              </button>
            </div>
          ) : (
            <button
              className="va-button"
              data-action="profileEdit"
              onClick={() => {
                edit(structuredClone(employee));
                notice("");
              }}
            >
              <Icon name="pencil" /> Chỉnh sửa hồ sơ
            </button>
          )),
      )}
      <div className="va-employee-identity">
        <span className="va-avatar">{initials(user.name)}</span>
        <div>
          <h2>{user.name}</h2>
          <p>
            {data.base.company || "Chưa cập nhật công ty"}
            <span> · </span>
            {data.base.department || "Chưa cập nhật phòng ban"}
          </p>
          <small>{user.username}</small>
        </div>
      </div>
      <nav className="va-profile-tabs" aria-label="Các mục hồ sơ">
        {profileTabs.map(([key, label]) => (
          <button
            key={key}
            data-profile-tab={key}
            aria-pressed={tab === key}
            onClick={() => {
              setTab(key);
              notice("");
            }}
          >
            <Icon name={key} />
            {label}
          </button>
        ))}
      </nav>
      <div id="va-profile-panel" key={tab}>
        {profileGroups[tab]?.map(([title, schema]) => (
          <section key={title} className="va-employee-section">
            <h2>{title}</h2>
            {fields(schema)}
          </section>
        ))}
        {tab === "basic" && (
          <section className="va-employee-section">
            <h2>File đính kèm</h2>
            <p className="va-small" style={{ marginTop: 10 }}>
              Tệp đính kèm được hiển thị trong phiên hiện tại.
            </p>
            {draft && (
              <label className="va-file-picker">
                Chọn file đính kèm
                <input
                  type="file"
                  id="va-employee-files"
                  multiple
                  onChange={(e) => {
                    const files = Array.from(e.target.files || []);
                    change((copy) =>
                      copy.files.push(...files.map((f) => f.name)),
                    );
                    e.target.value = "";
                  }}
                />
              </label>
            )}
            <div className="va-file-list">
              {data.files.length ? (
                data.files.map((file, i) => (
                  <div key={i}>
                    <Icon name="paperclip" />
                    <span>{file}</span>
                    {draft && (
                      <button
                        className="va-link va-danger"
                        data-remove-file={i}
                        aria-label={"Bỏ tệp " + file}
                        onClick={() =>
                          change((copy) => copy.files.splice(i, 1))
                        }
                      >
                        Bỏ tệp
                      </button>
                    )}
                  </div>
                ))
              ) : (
                <p className="va-small">Chưa có file đính kèm.</p>
              )}
            </div>
          </section>
        )}
        {collection && (
          <section className="va-employee-section">
            <div className="va-record-heading">
              <h2>{collection.title}</h2>
              {admin && (
                <button
                  className="va-button"
                  data-add-record={tab}
                  onClick={() => change((copy) => copy.records[tab].push({}))}
                >
                  <Icon name="plus" />
                  {collection.add}
                </button>
              )}
            </div>
            {data.records[tab].length ? (
              data.records[tab].map((row, i) => (
                <article className="va-employee-record" key={i}>
                  <div className="va-record-heading">
                    <h3>
                      {row.fullName ||
                        row.institution ||
                        row.company ||
                        collection.item + " " + (i + 1)}
                    </h3>
                    {draft && (
                      <button
                        className="va-link va-danger"
                        data-remove-record={tab + "." + i}
                        onClick={() =>
                          change((copy) => copy.records[tab].splice(i, 1))
                        }
                      >
                        Xóa mục này
                      </button>
                    )}
                  </div>
                  {fields(collection.fields, i)}
                </article>
              ))
            ) : (
              <div className="va-empty">
                <h3>Chưa có thông tin</h3>
                <p>Chọn “{collection.add}” để bổ sung vào hồ sơ.</p>
              </div>
            )}
          </section>
        )}
      </div>
      <div id="va-status" className="va-status" role="status">
        {message ||
          (draft
            ? "Đang chỉnh sửa · Thay đổi chỉ được giữ sau khi chọn Lưu hồ sơ."
            : "")}
      </div>
      <a href="/login.html?change=1" className="va-link va-password-link">
        <Icon name="lock-keyhole" />
        Đổi mật khẩu
      </a>
    </>
  );
}
